"""Validate the archive and exercise native kNN in a temporary local index."""
import gzip
import json
from uuid import uuid4

from embeddings import DIRECTORY, checked_vector, verify_files
from support import CONTRACT, ROOT, es, read_json, save_json


def run():
    manifest = read_json(DIRECTORY / "manifest.json")
    assert manifest["complete"] and manifest["embedding_contract"] == CONTRACT
    evidence = ROOT / "evidence"
    full = read_json(evidence / "audit_1950076.json")
    assert manifest["source_sha256"] == full["prepared"]
    verify_files(DIRECTORY, manifest)
    vectors = []
    for part in manifest["parts"]:
        with gzip.open(DIRECTORY / part["file"], "rt", encoding="utf8") as f:
            vectors.append(checked_vector(json.loads(next(f))[2]))
    index = "p1-check-" + uuid4().hex
    es("PUT", index, read_json(ROOT / "database/reviews.json"))
    try:
        for i, vector in enumerate(vectors):
            es("PUT", f"{index}/_doc/{i}", {"embedding":vector})
        es("POST", index + "/_refresh")
        for vector in vectors:
            result = es("POST", index + "/_search", {"size":1, "_source":False,
                "knn":{"field":"embedding", "k":1, "num_candidates":len(vectors),
                       "query_vector":vector}})
            assert result["hits"]["hits"][0]["_score"] > 0.99
    finally:
        es("DELETE", index)
    save_json(evidence / "archive.json", dict(counts=manifest["counts"],
        source_sha256=manifest["source_sha256"], verified_parts=len(vectors),
        queries=len(vectors), sampling="First vector of each part, self-query score > 0.99"))


if __name__ == "__main__":
    run()
