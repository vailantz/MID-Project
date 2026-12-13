"""Run a named global query or a batch, emitting JSON."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent / "src"))
from verification import verify
from mediator import execute, QUERIES, SourceError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", choices=(*QUERIES, "all", "verify"))
    parser.add_argument("--review", default="demo-6499-0")
    parser.add_argument("--listing", default="6499")
    parser.add_argument(
        "--limit", type=int, default=5, help="Displayed rows per query, 0 for all"
    )
    args = parser.parse_args()
    ids = QUERIES if args.query == "all" else [args.query]
    try:
        result = (
            verify(args.review)
            if args.query == "verify"
            else execute(ids, args.listing, args.limit)
        )
    except (ValueError, SourceError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
