"""Run with MWB_TEST_DISTRIBUTION=MWB_Win or MWB_Linux and the app's Python."""

import errno
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

REPO = Path(__file__).resolve().parents[1]
DISTRIBUTION = os.environ.get("MWB_TEST_DISTRIBUTION", "MWB_Linux")
sys.path[:0] = [str(REPO / DISTRIBUTION), str(REPO / DISTRIBUTION / "src")]

import analysis_cache as cache
import config_compat
import cwb
import cwb_backend
import enslave_perl
import file_operations
import pipeline_runtime as runtime
from gui.core import shiny_runner
from gui.core.prepared_archive import create_prepared_archive, has_prepared_archive_content


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        cwb_backend.reset_backend_usage()

    def tearDown(self):
        self.temporary.cleanup()

    def test_lock_excludes_a_second_writer_then_releases(self):
        lock = self.root / "analysis.lock"
        with cache.FileLock(lock):
            with self.assertRaises(RuntimeError):
                with cache.FileLock(lock):
                    pass
        with cache.FileLock(lock):
            pass

    def test_windows_lock_locks_and_unlocks_the_same_byte(self):
        calls = []
        fake = SimpleNamespace(LK_NBLCK=1, LK_UNLCK=2)

        def locking(descriptor, operation, length):
            calls.append((operation, length, os.lseek(descriptor, 0, os.SEEK_CUR)))

        fake.locking = locking
        with patch.object(cache, "_WINDOWS", True), patch.object(cache, "msvcrt", fake, create=True):
            with cache.FileLock(self.root / "windows.lock"):
                pass
        self.assertEqual(calls, [(1, 1, 0), (2, 1, 0)])

    def test_changed_bytes_invalidate_a_completed_run_even_with_original_mtime(self):
        artifact = self.root / "matrix.tsv"
        artifact.write_text("motif\ta\nm\t1\n")
        inputs = {"config": "same"}
        with cache.AnalysisCache(self.root) as state:
            state.complete_stage("statistics", inputs, [artifact])
            state.complete_run(inputs, {"id_motifs": str(artifact)})
            self.assertIsNotNone(state.completed_results(inputs))
        stamp = artifact.stat()
        artifact.write_text("motif\ta\nm\t2\n")
        os.utime(artifact, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        with cache.AnalysisCache(self.root) as state:
            self.assertIsNone(state.completed_results(inputs))

    def test_invalidating_a_stage_invalidates_its_dependants(self):
        artifact = self.root / "result"
        artifact.write_text("content")
        with cache.AnalysisCache(self.root) as state:
            state.complete_stage("import", {}, [artifact])
            state.complete_stage("dmt4", {}, [artifact], ("import",))
            state.invalidate("import")
            self.assertNotIn("dmt4", state.state["stages"])

    def test_unexpected_executor_fallback_is_not_cached(self):
        artifact = self.root / "result"
        artifact.write_text("content")
        with cache.AnalysisCache(self.root) as state:
            cwb_backend.record_backend_fallback()
            state.complete_stage("cwb", {}, [artifact])
            self.assertFalse(state.state["stages"]["cwb"]["cacheable"])

    def test_windows_r_layout_without_a_unix_lib_directory_can_be_cached(self):
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "text.conllu").write_text("1\ttest\ttest\tNOUN\t_\t_\t0\troot\t_\t_\n")
        metadata = self.root / "metadata.tsv"
        metadata.write_text("id\ntext\n")
        r_home = self.root / "R"
        for directory in ("bin", "etc", "library", "modules"):
            (r_home / directory).mkdir(parents=True)
        (r_home / "bin/R.dll").write_text("runtime")
        info = subprocess.CompletedProcess([], 0, json.dumps({"home": str(r_home),
                 "libraries": [str(r_home / "library")], "specifs_packages_available": True}), "")
        with patch.object(runtime, "execution_provenance", return_value=({"Rscript": {"path": "Rscript.exe"}}, {})), patch.object(cache, "_distribution_fingerprint", return_value={"version": "test"}), patch.object(cache.platform, "platform", return_value="Windows-test"), patch.object(cache.subprocess, "run", return_value=info):
            inputs = cache.build_run_inputs(self.root, {"input_type": "annotated_conllu",
                     "input_source_path": str(corpus), "path_metadata": str(metadata)})
        self.assertTrue(inputs["cacheable"], inputs.get("provenance_error"))

    def test_prepared_archive_resolves_shared_annotations(self):
        from zipfile import ZipFile
        analysis = self.root / "analysis"
        (analysis / "Textes_tagged").mkdir(parents=True)
        (analysis / "underscore_fix").mkdir()
        self.assertFalse(has_prepared_archive_content(analysis))
        tagged = self.root / "shared/tagged"
        underscore = self.root / "shared/underscore"
        for folder in (tagged, underscore):
            folder.mkdir(parents=True)
            (folder / "été.conllu").write_text("1\texemple\n", encoding="utf-8")
        with cache.AnalysisCache(analysis) as state:
            state.complete_stage("import", {}, [tagged, underscore],
                                 result={"tagged": str(tagged), "underscore_fix": str(underscore)})
        archive = self.root / "prepared.zip"
        result = create_prepared_archive(analysis, archive)
        self.assertEqual(result["file_count"], 2)
        with ZipFile(archive) as source:
            self.assertEqual(set(source.namelist()), {"Textes_tagged/été.conllu", "underscore_fix/été.conllu"})


class RuntimeTests(unittest.TestCase):
    def tearDown(self):
        cwb_backend.reset_backend_usage()

    def test_native_loader_failure_still_falls_back_to_docker(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            registry = root / "registry"
            registry.mkdir()
            success = subprocess.CompletedProcess([], 0, "CQP result", "")
            with patch.object(cwb_backend, "project_root", return_value=root), patch.object(cwb_backend, "prepare_registry_variant", return_value=str(registry)), patch.object(cwb_backend, "local_cwb_available", return_value=True), patch.object(cwb_backend, "local_cwb_env", return_value={}), patch.object(cwb_backend, "force_docker_cwb", return_value=False), patch.object(cwb_backend, "_run_local_perl_command", return_value=subprocess.CompletedProcess([], 1, "", "Missing native DLL")), patch.object(cwb_backend.subprocess, "run", return_value=success) as run:
                result = cwb_backend.run_perl_cqp_script("src/cqp_general.pl", [], str(registry))
            self.assertIs(result, success)
            self.assertEqual(run.call_args.args[0][0], "docker")
            self.assertTrue(cwb_backend.had_unexpected_fallback())

    def test_missing_perl_is_reported_as_a_failure(self):
        result = cwb_backend._run_local_perl_command(["mwb-missing-program"], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)

    @unittest.skipUnless(os.name == "nt" and DISTRIBUTION == "MWB_Win", "Windows only")
    def test_timeout_also_stops_child_processes(self):
        child = "import time; time.sleep(30)"
        parent = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {child!r}])"
        start = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            cwb_backend._run_local_perl_command([sys.executable, "-c", parent], capture_output=True, timeout=2)
        self.assertLess(time.monotonic() - start, 15)

    def test_windows_profiles_keep_their_annotator_and_import_source(self):
        old = {"annotator_tool": "stanza", "use_gpu": True, "input_mode": "prepared_conllu_zip",
               "path_corpus": "Data/Corpus/demo", "path_prepared_archive": "Data/demo.zip"}
        migrated = config_compat.normalize_analysis_config(old, REPO / DISTRIBUTION)
        self.assertEqual(migrated["annotator"], "stanza")
        self.assertTrue(migrated["use_gpu"])
        self.assertEqual(migrated["input_type"], "prepared_zip")
        self.assertEqual(migrated["input_source_path"], "Data/demo.zip")
        self.assertEqual(migrated["path_metadata"], str(Path("Data/Corpus/demo/metadata.tsv")))
        self.assertEqual(old["annotator_tool"], "stanza")

    def test_linux_profiles_keep_prepared_conllu_sources(self):
        migrated = config_compat.normalize_analysis_config(
            {"annotator_tool": "spacy", "prepared_conllu_dir": "annotated", "path_corpus": "corpus"}, REPO,
        )
        self.assertEqual(migrated["input_type"], "annotated_conllu")
        self.assertEqual(migrated["input_source_path"], "annotated")

    @unittest.skipUnless(DISTRIBUTION == "MWB_Win", "Only fixed in MWB_Win so far")
    def test_corpus_values_are_literal_in_cqp_queries(self):
        import tools
        self.assertEqual(tools.escape_cqp("aujourd'hui"), "aujourd'hui")
        self.assertEqual(tools.escape_cqp("Mr.?"), r"Mr\.\?")
        self.assertEqual(tools.escape_cqp('"'), r"\x22")
        self.assertEqual(tools.read_req_CQP('{lemma_"?",pos_"PUNCT"}{lemma="="}'),
                         r'[lemma="\?" & pos="PUNCT"][lemma="="]')

    @unittest.skipUnless(os.name == "nt" and DISTRIBUTION == "MWB_Win", "Windows only")
    def test_windows_finds_strawberry_perl_missing_from_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "Strawberry"
            perl = root / "perl/bin/perl.exe"
            perl.parent.mkdir(parents=True)
            perl.write_bytes(b"MZ")
            empty = Path(temporary) / "empty"
            empty.mkdir()
            with patch.object(cwb_backend, "_strawberry_roots", return_value=[root]), patch.dict(os.environ, {"PATH": str(empty)}):
                cwb_backend.ensure_perl_on_path()
                self.assertEqual(Path(cwb_backend.shutil.which("perl")), perl)
                before = os.environ["PATH"]
                cwb_backend.ensure_perl_on_path()
                self.assertEqual(os.environ["PATH"], before)

    def test_windows_native_binary_and_override(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            binary = root / "custom bidespantree.exe"
            binary.write_bytes(b"MZ" + bytes(32))
            binary.chmod(0o755)
            fake_os = SimpleNamespace(name="nt", X_OK=os.X_OK, access=os.access,
                                      environ={"MWB_BIDESPANTREE_BIN": str(binary)})
            with patch.object(runtime, "os", fake_os):
                self.assertEqual(runtime.native_mining_binary(root), binary)

    def test_docker_miner_uses_mounted_paths_and_preserves_or_restriction(self):
        with tempfile.TemporaryDirectory(prefix="MWB O'Brien ") as temporary:
            root = Path(temporary).resolve()
            (root / "BideSpanTree/bin").mkdir(parents=True)
            corpus = root / "Data/corpus space.txt"
            corpus.parent.mkdir()
            corpus.write_text("seqId 1\n1 -1\n")
            output = root / "Patterns_results/Closed/result.txt"
            with patch.object(runtime, "native_mining_binary", return_value=None), patch.object(runtime.subprocess, "run") as run:
                self.assertFalse(runtime.run_pattern_miner(root, corpus, output, 1, 2, 0, 1, 3, [5, 6]))
            config = (root / "BideSpanTree/bin/Load.ini").read_text()
            self.assertIn("CORPUS=/data/Data/corpus space.txt\n", config)
            self.assertIn("OR=5,6\n", config)
            command = run.call_args.args[0]
            self.assertIn(f"{root}:/data", command)
            self.assertIn("/data/Patterns_results/Closed/result.txt", command[-1])

    def test_docker_cwb_keeps_space_containing_mount_as_one_argument(self):
        with tempfile.TemporaryDirectory(prefix="MWB corpus ") as temporary:
            root = Path(temporary).resolve()
            source = root / "Data/vrt"
            source.mkdir(parents=True)
            (source / "merged.vrt").write_text("<text>example</text>")
            with patch.object(cwb, "project_root", return_value=root), patch.object(cwb, "local_cwb_available", return_value=False), patch.object(cwb.subprocess, "run") as run:
                cwb.main(dir_textes_vrt=source, dir_cwb_corpus=root / "Data/cwb")
            encode, index = [call.args[0] for call in run.call_args_list]
            self.assertIn(f"{root}:/workspace", encode)
            self.assertEqual(encode[encode.index("-f") + 1], "Data/vrt/merged.vrt")
            self.assertIn("cwb-makeall", index)

    def test_retry_tolerates_windows_sharing_violations_only(self):
        busy = PermissionError(errno.EACCES, "sharing violation")
        busy.winerror = 32
        operation = Mock(side_effect=[busy, busy, "copied"])
        with patch.object(file_operations.time, "sleep"):
            self.assertEqual(file_operations.retry_file_operation(operation), "copied")
        operation = Mock(side_effect=PermissionError(errno.EACCES, "access denied"))
        with self.assertRaises(PermissionError):
            file_operations.retry_file_operation(operation)
        self.assertEqual(operation.call_count, 1)

    def test_text_sizes_include_unicode_and_match_corpus_total(self):
        result = subprocess.CompletedProcess([], 0, "Résultats :\n10\n(all)  été  4\n(all)  autre  6\n", "")
        with tempfile.TemporaryDirectory() as temporary, patch.object(enslave_perl, "_run_script", return_value=result):
            path = Path(temporary) / "sizes.json"
            self.assertEqual(enslave_perl.save_text_sizes(path), (10, {"été": 4, "autre": 6}))
            self.assertEqual(json.loads(path.read_text())["total"], 10)

    def test_stanza_gpu_oom_recovers_on_cpu_for_remaining_files(self):
        from annotators.stanza_annotator import StanzaAnnotator, CoNLL
        annotator = StanzaAnnotator()
        gpu = Mock(side_effect=RuntimeError("CUDA out of memory"))
        cpu = Mock(return_value="document")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            text = root / "source.txt"
            text.write_text("Exemple.")
            with patch.object(annotator, "_build_pipeline", side_effect=[gpu, cpu]), patch.object(annotator, "_clear_torch_cuda_cache"), patch.object(CoNLL, "write_doc2conll") as save:
                annotator.annotate_files([("a", text), ("b", text)], root, "fr", True)
            self.assertEqual(cpu.call_count, 2)
            self.assertEqual(save.call_count, 2)
            self.assertTrue(annotator._force_cpu_after_oom)

    def test_spacy_multiline_export_has_valid_rows_and_sentence_ids(self):
        import spacy
        from annotators.spacy_annotator import SpacyAnnotator
        nlp = spacy.blank("fr")
        nlp.add_pipe("sentencizer")
        nlp.add_pipe("conll_formatter", config={"field_names": {}})
        doc = nlp("\nLe chat dort.\n\nLe chien court.\n")
        for sentence in SpacyAnnotator._serialize_conllu(doc).strip().split("\n\n"):
            rows = [line.split("\t") for line in sentence.splitlines()]
            self.assertTrue(all(len(row) == 10 for row in rows))
            self.assertEqual([int(row[0]) for row in rows], list(range(1, len(rows) + 1)))
            self.assertTrue(all(row[1].strip() for row in rows))
            self.assertTrue(all(0 <= int(row[6]) <= len(rows) for row in rows))


class ShinyTests(unittest.TestCase):
    def test_switching_analyses_restarts_only_the_owned_server(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary).resolve()
            (project / "src").mkdir()
            (project / "src/Shiny_CA.R").write_text("# fixture")
            manifests = []
            for name in ("one", "two"):
                root = project / "Data/analyses/demo" / name
                root.mkdir(parents=True)
                matrix = root / "matrix.tsv"
                matrix.write_text("motif\ta\nm\t1\n")
                manifest = root / "results_for_shiny.json"
                manifest.write_text(json.dumps({"id_motifs": "matrix.tsv"}))
                manifests.append(manifest)
            processes = [Mock(), Mock()]
            for process in processes:
                process.poll.return_value = None
            shiny_runner._SHINY_PROCESS = None
            shiny_runner._SHINY_CONTEXT = None
            try:
                with patch.object(shiny_runner, "project_root", return_value=project), patch.object(shiny_runner, "is_shiny_responding", return_value=False), patch.object(shiny_runner, "resolve_rscript", return_value="C:/Program Files/R/bin/Rscript.exe"), patch.object(shiny_runner.subprocess, "Popen", side_effect=processes) as launch:
                    first = shiny_runner.launch_shiny_embedded(manifests[0], analysis_root=manifests[0].parent)
                    self.assertIs(first, shiny_runner.launch_shiny_embedded(manifests[0], analysis_root=manifests[0].parent))
                    self.assertEqual(launch.call_count, 1)
                    shiny_runner.launch_shiny_embedded(manifests[1], analysis_root=manifests[1].parent)
                    processes[0].terminate.assert_called_once()
                    self.assertEqual(launch.call_count, 2)
                    args = launch.call_args.args[0]
                    self.assertEqual(args[0], "C:/Program Files/R/bin/Rscript.exe")
                    self.assertEqual(args[-1], str(manifests[1].parent))
            finally:
                shiny_runner._SHINY_PROCESS = None
                shiny_runner._SHINY_CONTEXT = None


if __name__ == "__main__":
    unittest.main()
