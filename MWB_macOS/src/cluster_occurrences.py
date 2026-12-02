"""Matrices par texte et relevé des bornes CQP pour le clustering interne."""
import csv
import gzip
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

import enslave_perl
import formate_patterns
import tools


def motif_occurrences(motif, registry_path):
    query = tools.read_req_CQP(motif)
    result = enslave_perl.cqp_occurrences(query, registry_path)
    if result.returncode or "CQP Error" in result.stderr:
        raise RuntimeError(f"Échec CQP pour {motif} : {result.stderr.strip()}")
    lines = iter(result.stdout.split("\n"))
    size = next(lines).strip()
    if not size.isdecimal():
        raise ValueError(f"Taille du résultat CQP illisible pour {motif} : {size!r}")
    count = 0
    for line in lines:
        if not line:
            continue
        start, end, text_id, forms = line.split("\t", 3)
        yield text_id, int(start), int(end), forms
        count += 1
    if count != int(size):
        raise ValueError(f"Résultat CQP incomplet pour {motif} : {count}/{size}")


def count_cluster_passages(patterns, clusters, medoids, registry_path, audit):
    raw_counts = {}
    cluster_counts = {}
    members = {key: list(dict.fromkeys(group)) for key, group in clusters.items()}
    memberships = Counter(motif for group in members.values() for motif in group)
    shared_hits = {}
    with gzip.open(audit, "wt", encoding="utf-8", newline="", compresslevel=3) as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["cluster", "médoïde", "motif", "texte", "début", "fin", "formes"])
        for key, group in members.items():
            medoid = medoids[key]
            if medoid not in group or medoid in cluster_counts:
                raise ValueError(f"Médoïde incohérent pour le cluster {key} : {medoid}")
            spans = set()
            for motif in group:
                if memberships[motif] > 1 and motif not in shared_hits:
                    shared_hits[motif] = list(motif_occurrences(motif, registry_path))
                hits = shared_hits[motif] if motif in shared_hits else motif_occurrences(motif, registry_path)
                per_text = Counter()
                for text_id, start, end, forms in hits:
                    per_text[text_id] += 1
                    spans.add((text_id, start, end))
                    writer.writerow((key, medoid, motif, text_id, start, end, forms))
                raw_counts[motif] = per_text
                memberships[motif] -= 1
                if not memberships[motif]:
                    shared_hits.pop(motif, None)
            cluster_counts[medoid] = Counter(text for text, _, _ in spans)

    # Les motifs hors cluster figurent aussi dans la matrice individuelle.
    for motif in patterns:
        if motif not in raw_counts:
            raw_counts[motif] = Counter(hit[0] for hit in motif_occurrences(motif, registry_path))
    raw = pd.DataFrame([raw_counts[motif] for motif in patterns], index=patterns).fillna(0).astype("int64")
    fused = pd.DataFrame(list(cluster_counts.values()), index=list(cluster_counts), columns=raw.columns)
    return raw, fused.fillna(0).astype("int64")


def clustered_text_tables(pattern_list, lexicon, args, cluster_dir, id_dir, execution_time, registry_path):
    """Le fichier _FUS est publié en dernier et identifie le nouveau mode de comptage."""
    id_dir = Path(id_dir)
    id_dir.mkdir(parents=True, exist_ok=True)
    total = len(pattern_list)
    prefix = f"{total}motifsTexte_df_distinct_"
    audit = id_dir / "occurrences_clusters.tsv.gz"
    clusters_path = Path(cluster_dir) / "Clusters" / f"{args}_clustering_3.pk"
    medoids_path = Path(cluster_dir) / "Medoids" / f"{args}_medoids_3.pk"
    clustering_time = max(clusters_path.stat().st_mtime_ns, medoids_path.stat().st_mtime_ns)
    if audit.is_file() and audit.stat().st_mtime_ns >= clustering_time:
        for fused_path in sorted(id_dir.glob(prefix + "*_FUS.tsv"), reverse=True):
            raw_path = fused_path.with_name(fused_path.name.replace("_FUS.tsv", ".tsv"))
            if raw_path.is_file() and fused_path.stat().st_mtime_ns >= audit.stat().st_mtime_ns:
                raw = pd.read_csv(raw_path, sep="\t", index_col=0, keep_default_na=False)
                fused = pd.read_csv(fused_path, sep="\t", index_col=0, keep_default_na=False)
                return raw, fused, raw_path, fused_path

    def label(pattern):
        return formate_patterns.from_int_to_str(pattern, lexicon)

    groups = tools.load_pickles(clusters_path)
    representatives = tools.load_pickles(medoids_path)
    if not groups or groups.keys() != representatives.keys():
        raise ValueError(f"Clusters et médoïdes incohérents pour {args}")
    clusters = {key: [label(m) for m in group] for key, group in groups.items()}
    medoids = {key: label(value[0]) for key, value in representatives.items()}
    timestamp = execution_time.strftime("%Y%m%d_%H%M%S")
    raw_path = id_dir / f"{prefix}{timestamp}.tsv"
    fused_path = id_dir / f"{prefix}{timestamp}_FUS.tsv"
    with TemporaryDirectory(dir=id_dir) as tmp:
        stage = Path(tmp)
        raw, fused = count_cluster_passages([label(p) for p in pattern_list], clusters, medoids,
                                            registry_path, stage / audit.name)
        raw.to_csv(stage / raw_path.name, sep="\t")
        fused.to_csv(stage / fused_path.name, sep="\t")
        for path in (raw_path, audit, fused_path):
            (stage / path.name).replace(path)
    return raw, fused, raw_path, fused_path
