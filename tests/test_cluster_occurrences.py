import csv
import gzip
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

platform = {"darwin": "macOS", "win32": "Win"}.get(sys.platform, "Linux")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / f"MWB_{platform}" / "src"))
import cluster_occurrences


class ClusterOccurrencesTest(unittest.TestCase):
    def test_only_identical_spans_in_the_same_text_and_cluster_are_merged(self):
        hits = {
            "a": [("T1", 1, 3, "a b c"), ("T2", 1, 3, "a b c")],
            "b": [("T1", 1, 3, "a b c"), ("T1", 1, 2, "a b"), ("T1", 2, 4, "b c d")],
            "c": [("T1", 1, 3, "a b c")],
            "d": [],
        }
        groups = {1: ["a", "b"], 2: ["a", "c"]}
        with tempfile.TemporaryDirectory() as tmp:
            audit = Path(tmp) / "occurrences_clusters.tsv.gz"
            with patch.object(cluster_occurrences, "motif_occurrences",
                              side_effect=lambda motif, registry: iter(hits[motif])) as query:
                raw, fused = cluster_occurrences.count_cluster_passages(
                    list(hits), groups, {1: "a", 2: "c"}, None, audit,
                )
            self.assertCountEqual([call.args[0] for call in query.call_args_list], hits.keys())
            self.assertEqual(raw["T1"].to_dict(), {"a": 1, "b": 3, "c": 1, "d": 0})
            self.assertEqual(fused.loc["a"].to_dict(), {"T1": 3, "T2": 1})
            self.assertEqual(fused.loc["c"].to_dict(), {"T1": 1, "T2": 1})
            with gzip.open(audit, "rt", encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream, delimiter="\t"))
            self.assertEqual(len(rows), 8)
            self.assertEqual({r["motif"] for r in rows if r["cluster"] == "1"
                              and r["texte"] == "T1" and r["début"] == "1" and r["fin"] == "3"}, {"a", "b"})
