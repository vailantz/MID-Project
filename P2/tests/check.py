"""Run offline contracts, compare the live batch, then interrupt each connection in turn."""

import argparse
import json
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mediator import execute, QUERIES, SourceError
from verification import verify


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def validate(profile):
    expected = json.loads((ROOT / "queries" / (profile + ".json")).read_text())
    actual = execute(QUERIES, "6499", 15)
    counts = {key: result["count"] for key, result in actual.items()}
    check(counts == expected["counts"], counts)
    for k, v in actual["Q09"]["rows"][0].items():
        check(abs(v - expected["stats"][k]) < 1e-8, k)
    museums = actual["Q02"]["rows"][:2]
    check(
        [m["distance_m"] for m in museums] == [99.0, 180.5]
        and museums[0]["sid"] != museums[1]["sid"],
        "distinct museum records",
    )
    check(museums[0]["phone"] is None and museums[1]["phone"] == "+351213610850", "contacts")
    check(all(r["snippet"] for r in actual["Q11"]["rows"]), "snippets")
    timeline = actual["Q12"]["rows"]
    check(len({row["pid"] for row in timeline}) == 6, "group eligibility")
    check(sum(row["lid"] is not None for row in timeline) == 6, "suggestions")
    if profile == "demo":
        first = actual["Q10"]["rows"][0]
        check(
            (first["lid"], first["eur"], first["matches"], first["restaurants"])
            == ("902424", 134, 2, 9),
            "Q10 ranking",
        )
        check(verify("demo-6499-0")["verified"], "stay")
        check(not verify("demo-6499-1")["verified"], "unlinked review")
    for source, var, value, key, other in [
        ("A1", "ES_URL", "http://127.0.0.1:1", "Q09", "Q01"),
        ("A2", "MONGO_URI", "mongodb://127.0.0.1:1", "Q01", None),
        ("B1", "P2_PORT", "1", "Q01", "Q02"),
        ("B2", "P2_BASEX", str(ROOT / ".runtime/missing"), "Q02", "Q01"),
    ]:
        with patch.dict(os.environ, {var: value}):
            try:
                execute([key], "6499", 1)
            except SourceError as exc:
                check(str(exc).startswith(source + " "), str(exc))
            else:
                raise AssertionError("Undetected outage " + source)
            if other:
                check(execute([other], "6499", 1)[other]["count"] == counts[other], other)
        print(source, "outage passed")
    print(profile, counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["offline", "demo", "full"])
    args = parser.parse_args()
    tests = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    if not unittest.TextTestRunner().run(tests).wasSuccessful():
        sys.exit(1)
    if args.profile != "offline":
        validate(args.profile)
