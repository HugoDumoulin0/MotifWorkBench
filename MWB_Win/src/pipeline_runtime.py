"""Platform-specific executables used by the shared analysis pipeline."""

from __future__ import annotations

import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys

from cwb_backend import docker_user_args, force_docker_cwb, local_binary, local_cwb_available
from r_runtime import resolve_rscript


def prepend_project_bins(project_root):
    root = Path(project_root)
    names = ("bin_win", "bin") if os.name == "nt" else ("bin",)
    paths = [str(root / name) for name in names if (root / name).is_dir()]
    os.environ["PATH"] = os.pathsep.join([*paths, os.environ.get("PATH", "")])


def mining_binary_candidates(project_root):
    root = Path(project_root)
    override = os.environ.get("MWB_BIDESPANTREE_BIN", "").strip()
    paths = [Path(override).expanduser().resolve()] if override else []
    if os.name == "nt":
        paths += [root / "BideSpanTree/bin/bidespantree.exe", root / "BideSpanTree/bin_win/bidespantree.exe"]
    paths += [root / "BideSpanTree/bin/bidespantree"]
    return paths


def native_mining_binary(project_root):
    """Select a binary for this host, keeping the Windows override and .exe paths."""
    for path in mining_binary_candidates(project_root):
        if not path.is_file() or not os.access(path, os.X_OK):
            continue
        with path.open("rb") as source:
            header = source.read(20)
        if os.name == "nt" and header.startswith(b"MZ"):
            return path
        if sys.platform == "linux" and len(header) >= 20 and header.startswith(b"\x7fELF"):
            byteorder = "little" if header[5] == 1 else "big"
            machine = int.from_bytes(header[18:20], byteorder)
            expected = {"x86_64": 62, "amd64": 62, "aarch64": 183, "arm64": 183}.get(platform.machine().lower())
            if machine == expected:
                return path
        if sys.platform == "darwin" and header[:4] in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xca\xfe\xba\xbe"):
            return path
    return None


def _write_mining_config(path, corpus, minsup, threads, gap_min, gap_max, itemset_min, restriction):
    settings = [f"MINSUP={minsup}", f"CORPUS={corpus}", f"THREAD={threads}",
                f"GAPMIN={gap_min}", f"GAPMAX={gap_max}", f"NB_ITEMSET_MIN={itemset_min}"]
    if restriction:
        settings.append("OR=" + ",".join(map(str, restriction)))
    path.write_text("\n".join(settings) + "\n", encoding="utf-8", newline="\n")


def run_pattern_miner(project_root, corpus, output, minsup, threads, gap_min, gap_max, itemset_min, restriction):
    """Run native BideSpanTree or Docker. Return whether native execution failed."""
    root, corpus, output = (Path(path).resolve() for path in (project_root, corpus, output))
    output.parent.mkdir(parents=True, exist_ok=True)
    binary = native_mining_binary(root)
    unexpected_fallback = False
    if binary is not None:
        _write_mining_config(binary.parent / "Load.ini", corpus.as_posix(), minsup, threads,
                             gap_min, gap_max, itemset_min, restriction)
        try:
            with output.open("w", encoding="utf-8", newline="\n") as stream:
                subprocess.run([str(binary)], cwd=binary.parent, stdout=stream, stderr=subprocess.PIPE,
                               text=True, encoding="utf-8", check=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return False
        except (OSError, subprocess.CalledProcessError):
            unexpected_fallback = True

    # Docker reads its own mounted paths, never a Windows drive or a host absolute path.
    container_corpus = "/data/" + corpus.relative_to(root).as_posix()
    container_output = "/data/" + output.relative_to(root).as_posix()
    _write_mining_config(root / "BideSpanTree/bin/Load.ini", container_corpus, minsup, threads,
                         gap_min, gap_max, itemset_min, restriction)
    command = ("cd /data/BideSpanTree/bin && chmod +x bidespantree && "
               f"./bidespantree > {shlex.quote(container_output)}")
    try:
        subprocess.run(["docker", "run", "--rm", "--platform", "linux/amd64", *docker_user_args(),
                        "-v", f"{root}:/data", "ubuntu:22.04", "bash", "-c", command],
                       check=True, capture_output=True, text=True, encoding="utf-8",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.CalledProcessError) as error:
        details = getattr(error, "stderr", "") or str(error)
        raise RuntimeError(f"Impossible d'exécuter BideSpanTree. Vérifiez le binaire natif ou le démarrage de Docker.\n{details}") from error
    return unexpected_fallback


def execution_provenance(project_root, fingerprint):
    """Fingerprint the selected native tools and immutable Docker image IDs."""
    root = Path(project_root)
    tools = {"Rscript": fingerprint(resolve_rscript())}
    images = set()
    native_cwb = local_cwb_available() and not force_docker_cwb()
    tools["cwb_backend"] = "local" if native_cwb else "docker"
    if native_cwb:
        for name in ("perl", "cqp", "cwb-encode", "cwb-makeall"):
            executable = shutil.which(name) if name == "perl" else local_binary(name)
            tools[name] = fingerprint(executable)
    else:
        images.add("motifworkbench-cwb")
    binary = native_mining_binary(root)
    tools["bidespantree"] = fingerprint(binary or root / "BideSpanTree/bin/bidespantree")
    tools["mining_backend"] = "local" if binary is not None else "docker"
    if binary is None:
        images.add("ubuntu:22.04")
    identities = {}
    if images:
        docker = shutil.which("docker")
        if not docker:
            raise ValueError("Missing Docker provenance")
        tools["docker"] = fingerprint(docker)
        for name in sorted(images):
            result = subprocess.run([docker, "image", "inspect", "--format", "{{.Id}}", name],
                                    check=True, capture_output=True, text=True, encoding="utf-8", timeout=10,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            identity = result.stdout.strip()
            if not identity.startswith("sha256:"):
                raise ValueError(f"Unknown Docker image identity: {name}")
            identities[name] = identity
    return tools, identities
