"""Publish aggregate checks only. Run after test_databases.py in a dedicated P1 installation."""

from collections import Counter
import csv
from datetime import date
from itertools import islice
import platform

from ingest import search
from quotes import eligible_properties
from rules import date_value, phone_value
from support import (DATABASE, DATA, ORIGINALS, REPORTS, INDEX, PEOPLE_INDEX, ROOT,
                     checksum, es, mongo, read_json, require_ready, save_json)


def inputs(n):
    stages = {}
    hosts = {p["host_person_id"] for p in read_json(DATA / "79189_2.json")}
    overlap = set()
    affected = {"no_date":set(), "no_comment":set(), "no_point":set(), "no_scrape":set()}
    for folder, stage in [(ORIGINALS, "original"), (DATA, "prepared")]:
        counts = Counter(reviews=0, no_date=0, no_comment=0, no_point=0, no_scrape=0)
        if folder == DATA:
            counts.update(reviewer_phone_issues=0, reviewer_name_issues=0)
        with (folder / "79189_1.csv").open(encoding="utf-8-sig", newline="") as f:
            for row in islice(csv.DictReader(f), n if folder == ORIGINALS else None):
                counts["reviews"] += 1
                counts["no_comment"] += not row["comments"]
                try:
                    valid = 2000 <= date.fromisoformat(row["date"]).year <= 2027
                except ValueError:
                    valid = bool(date_value(row["date"]))
                counts["no_date"] += not valid
                if folder == DATA:
                    if row["person_id"] in hosts:
                        overlap.add(row["person_id"])
                    if not valid:
                        affected["no_date"].add(row["review_id"])
                    if not row["comments"]:
                        affected["no_comment"].add(row["review_id"])
                    counts["reviewer_name_issues"] += not row["reviewer_name"].strip()
                    counts["reviewer_phone_issues"] += phone_value(row["reviewer_phone"]) is None
        properties = read_json(folder / "79189_2.json")
        counts["listings"] = len(properties)
        for listing in properties:
            loc = listing["location"]
            lat, lon = loc["latitude"], loc["longitude"]
            bad_point = lat is None or lon is None or abs(lat) > 90 or abs(lon) > 180
            counts["no_point"] += bad_point
            if folder == DATA:
                if bad_point:
                    affected["no_point"].add(listing["listing_id"])
                if not date_value(listing["last_scraped"]):
                    affected["no_scrape"].add(listing["listing_id"])
            counts["no_scrape"] += not date_value(listing["last_scraped"])
        stages[stage] = dict(counts)
    stages["prepared_families"] = {field:len(keys) for field, keys in affected.items()}
    return stages, len(overlap)


def plan(cursor, index):
    explain = cursor.explain()
    stats = explain["executionStats"]
    def indexes(node):
        if isinstance(node, dict):
            if "indexName" in node:
                yield node["indexName"]
            for child in node.values():
                yield from indexes(child)
        elif isinstance(node, list):
            for child in node:
                yield from indexes(child)
    used = sorted(set(indexes(explain["queryPlanner"]["winningPlan"])))
    assert index in used and stats["nReturned"]
    return {"indexes": used, **{k: stats[k] for k in ("nReturned", "totalKeysExamined", "totalDocsExamined")}}


def audit():
    require_ready()
    tests = read_json(REPORTS / "tests.json")
    prep = read_json(REPORTS / "preparation.json")
    loaded = read_json(REPORTS / "ingestion.json")
    assert tests["status"] == "PASS" and tests["reviews"] == prep["logical_reviews"]
    assert tests["started_at"] >= loaded["finished_at"]
    stages, overlap = inputs(tests["reviews"])
    assert stages["prepared"]["reviews"] == prep["review_observations"]
    first = search("quiet", "2025-01-01", 0, 3)
    second = search("quiet", "2025-01-01", 3, 3)
    assert first["total"] == tests["recent_quiet_reviews"]
    sample = first["hits"] + second["hits"]
    assert len({h["review"]["review_id"] for h in sample}) == 6
    assert all(h["highlights"] and h["review"]["listing_id"] and
               h["review"]["date"] >= "2025-01-01" for h in sample)
    review = sample[0]["review"]
    months = es("POST", INDEX+"/_search", {"size": 0,
        "query": {"term": {"listing_id": review["listing_id"]}},
        "aggs": {"months": {"date_histogram": {"field":"date","calendar_interval":"month"}}}})
    assert months["aggregations"]["months"]["buckets"]
    assert es("POST",INDEX+"/_count",{"query":{"term":{"person_id":review["person_id"]}}})["count"]
    edit = es("POST",INDEX+"/_search",{"size":1,"query":{"term":{"quality_flags":"changed_review_score"}}})["hits"]["hits"][0]["_source"]
    assert len(edit["observations"]) >= 2 and edit["resolution"]
    def missing(field):
        return es("POST",INDEX+"/_count",{"query":{"bool":{"must_not":{"exists":{"field":field}}}}})["count"]
    def profiles_with(flag):
        return es("POST",PEOPLE_INDEX+"/_count",{"query":flag})["count"]
    profile_evidence = {}
    for field, flags in [("phone", ["missing_phone","invalid_phone"]), ("name", ["missing_name"])]:
        flagged = {"terms":{"quality_flags":flags}}
        profile_evidence[field] = {
            "flagged_profiles":profiles_with(flagged),
            "flagged_with_value":profiles_with({"bool":{"filter":[flagged,{"exists":{"field":field}}]}}),
            "without_value":profiles_with({"bool":{"must_not":{"exists":{"field":field}}}}),
        }
    with mongo() as client:
        db = client[DATABASE]
        plans = {
            "accepted_nif": plan(db.owners.find({"fiscal.nif":{"$eq":"210000007","$type":"string"}}).sort("owner_id",1), "fiscal.nif_1"),
            "radius_400m": plan(db.accommodation.find({"location.point":{"$near":{
                "$geometry":{"type":"Point","coordinates":[-9.14,38.71]},"$maxDistance":400}}}), "location.point_2dsphere"),
        }
        stages["resolved"] = dict(reviews=tests["reviews"], no_comment=missing("comments"),
            no_date=missing("date"), listings=tests["properties"],
            no_point=db.accommodation.count_documents({"location.latitude":None}),
            no_scrape=db.accommodation.count_documents({"last_scraped":None}))
        assert eligible_properties(db,offset=3,size=3) == eligible_properties(db)[3:6]
        fiscal = Counter(d["fiscal"]["issue"] or "accepted" for d in db.owners.find({},{"fiscal.issue":1}))
        versions = {"python":platform.python_version(),"mongodb":client.server_info()["version"],
                    "elasticsearch":es("GET","")["version"]["number"]}
    result = dict(versions=versions, seeds={**prep["seed"], "quotes":prep["price_quotes"]["seed"]}, checks=tests, quality=stages,
                  reviewer_profiles=profile_evidence, fiscal=fiscal, prepared_profile_overlap=overlap, plans=plans,
                  review_flags=loaded["review_flags"], property_flags=loaded["property_flags"],
                  original={p.name:checksum(p) for p in ORIGINALS.glob("79189*")},
                  prepared=prep["sha256"], owners_sha256=checksum(DATA/"owners.json"),
                  search_excerpts_and_paging=True, property_paging=True,
                  monthly_buckets=True, reviewer_filter=True, edit_history=True)
    path = ROOT / "evidence" / ("audit_%d.json" % tests["reviews"])
    path.parent.mkdir(exist_ok=True)
    save_json(path, result)
    print(path)


if __name__ == "__main__":
    audit()
