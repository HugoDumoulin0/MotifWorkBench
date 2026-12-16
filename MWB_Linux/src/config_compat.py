"""Read earlier Windows and Linux profiles using the shared configuration schema."""

from pathlib import Path


def normalize_analysis_config(config, project_root):
    config = dict(config)
    config.setdefault("annotator", config.get("annotator_tool", "spacy"))
    if config["annotator"] not in {"spacy", "stanza"}:
        config["annotator"] = "spacy"
    mode = config.get("input_mode", config.get("input_type", "raw_txt"))
    config["input_type"] = {"raw": "raw_txt", "prepared_conllu": "annotated_conllu",
                            "prepared_conllu_zip": "prepared_zip"}.get(mode, mode)
    if config.get("prepared_archive_zip"):
        config["input_type"] = "prepared_zip"
    elif config.get("prepared_conllu_dir"):
        config["input_type"] = "annotated_conllu"
    if not config.get("input_source_path"):
        if config["input_type"] == "annotated_conllu":
            config["input_source_path"] = config.get("path_annotated_corpus") or config.get("prepared_conllu_dir", "")
        elif config["input_type"] == "prepared_zip":
            config["input_source_path"] = config.get("path_prepared_archive") or config.get("prepared_archive_zip", "")
    corpus = config.get("metadata_corpus_dir") or config.get("path_corpus", "")
    if corpus:
        config["metadata_corpus_dir"] = corpus
        if not config.get("path_metadata"):
            config["path_metadata"] = str(Path(corpus) / "metadata.tsv")
        if not config.get("selected_corpus"):
            config["selected_corpus"] = Path(corpus).name
    for key in ("annotator_tool", "input_mode", "path_corpus", "path_annotated_corpus",
                "path_prepared_archive", "prepared_conllu_dir", "prepared_archive_zip"):
        config.pop(key, None)
    return config
