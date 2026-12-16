"""Exercise a standalone distribution with real CWB, mining, R and Shiny.

Usage: python tests/smoke_pipeline.py MWB_Linux [--docker]
The application's dependencies, R packages and Docker images must be installed.
All analysis files are written to an isolated temporary project.
"""

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
from unittest.mock import patch


def exercise(distribution, force_docker=False, raw_input=False):
    source = Path(__file__).resolve().parents[1] / distribution
    with tempfile.TemporaryDirectory(prefix="MWB test été O'Brien ") as temporary:
        root = Path(temporary).resolve()
        for folder in ("gui", "src", "bin", "bin_win", "BideSpanTree/bin"):
            if (source / folder).exists():
                shutil.copytree(source / folder, root / folder, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        sys.path[:0] = [str(root), str(root / "src")]
        if force_docker:
            os.environ["MWB_FORCE_DOCKER_CWB"] = "1"
        from gui.config.settings import DEFAULT_CONFIG
        from gui.core.analysis_paths import create_analysis_structure
        from gui.core.prepared_archive import create_prepared_archive
        from gui.core import shiny_runner
        from main import run_analysis

        corpus = root / "Data/Corpus/demo"
        corpus.mkdir(parents=True)
        specimens = {"été": ("chat", "dort", "dormir"), "autre": ("chat", "court", "courir"),
                     "chien": ("chien", "dort", "dormir"), "dernier": ("chien", "court", "courir")}
        for name, (noun, verb, lemma) in specimens.items():
            sentence = (f"1\tLe\tle\tDET\t_\t_\t2\tdet\t_\t_\n"
                        f"2\t{noun}\t{noun}\tNOUN\t_\t_\t3\tnsubj\t_\t_\n"
                        f"3\t{verb}\t{lemma}\tVERB\t_\t_\t0\troot\t_\t_\n"
                        "4\t.\t.\tPUNCT\t_\t_\t3\tpunct\t_\t_\n\n")
            (corpus / f"{name}.conllu").write_text(sentence * 2, encoding="utf-8")
            if raw_input:
                (corpus / f"{name}.txt").write_text(f"Le {noun} {verb}.\n" * 2, encoding="utf-8")
        metadata = corpus / "metadata.tsv"
        metadata.write_text("id\tgenre\nété\ta\nautre\ta\nchien\tb\ndernier\tb\n", encoding="utf-8")
        config = {**DEFAULT_CONFIG, "mode": "gui", "input_type": "annotated_conllu",
                  "input_source_path": str(corpus), "metadata_corpus_dir": str(corpus),
                  "path_metadata": str(metadata), "selected_corpus": "demo",
                  "analysis_group_name": "analyse_demo", "list_itemset_min": [2],
                  "list_minsup_percent": [25], "internal_clustering": True, "specifs": True,
                  "liste_seuils_lemma": [5], "liste_seuils_bigrams": [5], "list_metadata": ["id", "genre"],
                  "threads": 2}
        if raw_input:
            config.update(input_type="raw_txt", use_gpu=False, annotator="spacy")
        logs = []

        def log(message):
            logs.append(message)
            if "LEVEL:0" in message:
                print(message, flush=True)

        paths = create_analysis_structure("analyse_demo", "first", config)
        print(f"{distribution}: full pipeline", flush=True)
        results = run_analysis(config, paths=paths, log_callback=log)
        assert results and all(Path(path).is_file() for path in results.values())
        sizes = json.loads((paths["root"] / "Patterns_results/text_sizes.json").read_text())
        assert sizes["total"] == 32 and sizes["texts"]["été"] == 8, sizes
        state = json.loads((paths["root"] / ".analysis_cache.json").read_text())
        assert all(record["cacheable"] for record in state["stages"].values()), "Executor provenance incomplete"
        print(f"{distribution}: {len(results)} matrices and text sizes OK", flush=True)

        with patch("main.run_pattern_miner", side_effect=AssertionError("Mining was repeated")), patch("main.cwb.main", side_effect=AssertionError("CWB was repeated")):
            assert run_analysis(config, paths=paths, log_callback=log) == results
        assert any("Analyse complète vérifiée" in message for message in logs)
        print(f"{distribution}: verified complete-run reuse OK", flush=True)

        archive = root / "prepared.zip"
        create_prepared_archive(paths["root"], archive)
        config_zip = {**config, "input_type": "prepared_zip", "input_source_path": str(archive)}
        zip_paths = create_analysis_structure("analyse_demo", "from_zip", config_zip)
        zipped_results = run_analysis(config_zip, paths=zip_paths, log_callback=log)
        assert zipped_results and (zip_paths["root"] / "metadata.tsv").is_file()
        print(f"{distribution}: prepared archive round trip OK", flush=True)

        manifest = shiny_runner.save_results_for_shiny(results, paths["root"], metadata)
        check_script = Path(__file__).with_name("check_shiny_pca.R")
        checked = subprocess.run([shiny_runner.resolve_rscript(), str(check_script),
                                  str(root / "src/Shiny_CA.R"), str(manifest), str(paths["root"])],
                                 capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert checked.returncode == 0, checked.stdout + checked.stderr
        print(f"{distribution}: PCA normalized counts, factor computation and CA OK", flush=True)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        try:
            shiny_runner.launch_shiny_embedded(manifest, port=port, analysis_root=paths["root"])
            if not shiny_runner.wait_for_shiny(port=port, timeout_s=30):
                raise AssertionError((paths["root"] / "shiny.log").read_text())
            print(f"{distribution}: Shiny server responded with HTTP 200", flush=True)
        finally:
            shiny_runner.stop_shiny(port=port)


if __name__ == "__main__":
    exercise(sys.argv[1], "--docker" in sys.argv[2:], "--raw" in sys.argv[2:])
