"""Instantiate the complete GUI in an isolated project without changing user data."""

import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")


def exercise(distribution):
    source = Path(__file__).resolve().parents[1] / distribution
    with tempfile.TemporaryDirectory(prefix="MWB gui ") as temporary:
        root = Path(temporary).resolve()
        for folder in ("gui", "src", "docs"):
            shutil.copytree(source / folder, root / folder, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        corpus = root / "Data/Corpus/demo"
        corpus.mkdir(parents=True)
        (corpus / "exemple.txt").write_text("Un exemple.", encoding="utf-8")
        metadata = corpus / "metadata.tsv"
        metadata.write_text("id\tgenre\nexemple\ttest\n", encoding="utf-8")
        sys.path[:0] = [str(root), str(root / "src")]
        from PyQt6.QtWidgets import QApplication, QFileDialog, QPushButton
        from gui.main_window import MainWindow
        from gui.pages.config_page import ConfigPage
        from gui.dialogs.metadata_wizard_dialog import MetadataWizardDialog

        app = QApplication([])
        window = MainWindow()
        page = window.findChild(ConfigPage)
        assert page is not None
        assert any("metadata.tsv" in button.text() for button in page.findChildren(QPushButton))
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(metadata), "TSV")):
            page._btn_pick_metadata.click()
        assert page.get_current_config()["path_metadata"] == str(metadata)
        wizard = MetadataWizardDialog(page.get_current_config(), window)
        assert wizard.get_result_config()["path_metadata"] == str(metadata)
        wizard.close()
        window.close()
        app.processEvents()
        print(f"{distribution}: all GUI pages and metadata selector OK")


if __name__ == "__main__":
    exercise(sys.argv[1])
