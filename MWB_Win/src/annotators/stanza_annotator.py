"""
Annotateur Stanza (Stanford NLP).
@jcharlesDS (2026)
"""

import io
import os
import inspect
from contextlib import redirect_stderr, redirect_stdout

import stanza
from stanza.pipeline.core import DownloadMethod
from stanza.utils.conll import CoNLL
from stanza.resources.common import DEFAULT_MODEL_DIR
from pathlib import Path
from typing import List, Tuple

from .base import BaseAnnotator


class StanzaAnnotator(BaseAnnotator):
    """Annotateur utilisant Stanza (Stanford NLP)."""

    def __init__(self):
        self._pipelines = {}
        self._force_cpu_after_oom = False

    @staticmethod
    def _forward_captured_text(text: str, log_callback=None) -> None:
        if not text or not log_callback:
            return
        for line in text.splitlines():
            line = line.strip()
            if line:
                log_callback(line)

    def get_name(self) -> str:
        return "Stanza"

    def supports_gpu(self) -> bool:
        return True

    def get_model_name(self, language: str, use_gpu: bool) -> str:
        """Stanza utilise le même modèle pour CPU et GPU."""
        return language

    def check_model_available(self, language: str, use_gpu: bool) -> bool:
        """Vérifie si le modèle Stanza est installé."""
        model_dir = Path(DEFAULT_MODEL_DIR) / language
        return model_dir.exists() and len(list(model_dir.glob("*"))) > 0

    def download_model(self, language: str, use_gpu: bool, log_callback=None):
        """Télécharge le modèle Stanza."""
        def _log(msg):
            if log_callback:
                log_callback(msg)

        _log(f"Téléchargement du modèle Stanza '{language}'...")
        try:
            stdout_buffer = io.StringIO()
            stderr_buffer = io.StringIO()
            with redirect_stdout(stdout_buffer), redirect_stderr(stderr_buffer):
                stanza.download(language)
            self._forward_captured_text(stdout_buffer.getvalue(), log_callback)
            self._forward_captured_text(stderr_buffer.getvalue(), log_callback)
            _log(f"Modèle Stanza '{language}' téléchargé avec succès.")
        except Exception as e:
            _log(f"Erreur lors du téléchargement du modèle Stanza: {e}")
            raise

    def annotate_files(
        self,
        input_files: List[Tuple[str, Path]],
        output_dir: Path,
        language: str,
        use_gpu: bool,
        log_callback=None,
        progress_callback=None,
        should_stop_callback=None
    ) -> str:
        """Annote les fichiers avec Stanza."""
        def _log(msg):
            if log_callback:
                log_callback(msg)

        os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
        self._force_cpu_after_oom = False
        self._pipelines = {}
        _log(f"Initialisation du pipeline Stanza (langue={language}, GPU={use_gpu})...")
        try:
            nlp, _ = self._get_pipeline(language, use_gpu)
        except Exception as error:
            if not use_gpu or not self._is_cuda_oom(error):
                raise
            _log("Mémoire GPU insuffisante avec Stanza, nouvelle tentative en CPU...")
            self._clear_torch_cuda_cache()
            self._force_cpu_after_oom = True
            nlp, _ = self._get_pipeline(language, False)

        # Annoter chaque fichier
        total = len(input_files)
        for i, (texte_id, input_path) in enumerate(input_files, 1):
            if should_stop_callback and should_stop_callback():
                _log("Annotation interrompue à la demande de l'utilisateur.")
                return language
            output_path = output_dir / f"{texte_id}.conllu"

            try:
                with open(input_path, "r", encoding="utf-8") as f:
                    text = f.read()

                try:
                    doc = nlp(text)
                except Exception as error:
                    if not use_gpu or self._force_cpu_after_oom or not self._is_cuda_oom(error):
                        raise
                    _log("Mémoire GPU insuffisante avec Stanza, poursuite de l'annotation en CPU...")
                    self._clear_torch_cuda_cache()
                    self._force_cpu_after_oom = True
                    self._pipelines.pop((language, True), None)
                    nlp, _ = self._get_pipeline(language, False)
                    doc = nlp(text)
                CoNLL.write_doc2conll(doc, str(output_path))

                _log(f"\t [{i}/{total}] {texte_id} annoté et sauvegardé: {output_path}")

                if progress_callback:
                    progress_callback(texte_id, i, total)

            except Exception as e:
                _log(f"\t [ERREUR] {texte_id}: {e}")
                raise
        return language

    def _build_pipeline(self, language: str, use_gpu: bool):
        """Construit un pipeline Stanza avec une configuration prudente."""
        pipeline_kwargs = {
            "lang": language,
            "use_gpu": use_gpu,
        }

        pipeline_sig = inspect.signature(stanza.Pipeline)
        if "download_method" in pipeline_sig.parameters:
            pipeline_kwargs["download_method"] = DownloadMethod.REUSE_RESOURCES
        if "depparse_min_length_to_batch_separately" in pipeline_sig.parameters:
            pipeline_kwargs["depparse_min_length_to_batch_separately"] = 150
        if "depparse_batch_size" in pipeline_sig.parameters:
            pipeline_kwargs["depparse_batch_size"] = 400

        return stanza.Pipeline(**pipeline_kwargs)

    def _get_pipeline(self, language: str, use_gpu: bool):
        """Retourne un pipeline mis en cache pour la langue et le device demandés."""
        effective_use_gpu = use_gpu and not self._force_cpu_after_oom
        key = (language, effective_use_gpu)
        if key not in self._pipelines:
            self._pipelines[key] = self._build_pipeline(language, effective_use_gpu)
        return self._pipelines[key], effective_use_gpu

    def _is_cuda_oom(self, error: Exception) -> bool:
        """Détecte une erreur mémoire CUDA/PyTorch."""
        message = str(error).lower()
        return "cuda out of memory" in message or "out of memory" in message

    def _clear_torch_cuda_cache(self):
        """Libère le cache CUDA PyTorch si disponible."""
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass

    def get_display_name(self) -> str:
        return "Stanza"

    def get_tooltip(self) -> str:
        return "Stanford NLP - Haute précision, support GPU (PyTorch)"
