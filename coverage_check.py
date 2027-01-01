"""Cross-record checks shared by the public intake and archive validators."""
from collections import Counter

POINT = {"source_id", "condition_id", "original_value", "original_unit",
         "conversion", "replicate", "digitization"}


def coverage_error(paper):
    rows = paper["observations"] + [point for group in paper["series"]
                                     for point in group["thresholds"]]
    dataset = paper.get("dataset")
    if not dataset:
        return "dataset" if any(POINT.intersection(r) for r in rows) else None
    sources = {s["id"] for s in dataset["sources"]}
    conditions = {c["id"] for c in dataset["conditions"]}
    if len(sources) != len(dataset["sources"]) or len(conditions) != len(dataset["conditions"]):
        return "duplicate-metadata-id"
    if any(not POINT.issubset(row) for row in rows):
        return "point-metadata"
    if {row["condition_id"] for row in rows} != conditions:
        return "conditions"
    counts = Counter(row["source_id"] for row in rows)
    if not counts.keys() <= sources:
        return "source"
    for source in dataset["sources"]:
        if source["excluded"] and source["reason"].strip().lower() in {"none", "unknown", "n/a", "?"}:
            return "exclusion-reason"
        if source["expected"] != counts[source["id"]] + source["excluded"]:
            return "coverage"
    return None
