"""Integration checks with disposable copies of local records."""

from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import platform_ops as op
import nlp
import ingest
from identity import GUESTS, guest_document
from stays import apply, change, quote, state
from support import DATABASE, INDEX, PEOPLE_INDEX, ROOT, es, mongo, read_json, save_json


def rejected(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except ValueError as exc:
        return str(exc)
    raise AssertionError("Invalid command accepted")


def check_mongo(db, tmp):
    ledger = db.calendars.find_one({"_id": "6499"})
    assert ledger and ledger["capacity"]
    tmp.calendars.insert_one(deepcopy(ledger))
    for guest in GUESTS:
        tmp.people.insert_one(db.people.find_one({"_id": guest}))
    old = guest_document(0)
    duplicate = rejected(op.renew, "mdb", GUESTS[0], guest_document(1), tmp)
    op.renew("mdb", GUESTS[0], dict(guest_document(9000000), expires_on="2040-01-01"), tmp)
    assert op.identify("mdb", op.validate_document(old), tmp)["identity_document"] == dict(
        guest_document(9000000), expires_on="2040-01-01"
    )
    start, end = "2027-07-01", "2027-07-08"
    before = quote(ledger, start, end)
    assert before["total"] == 7 * 14900 - 7 * 745 + 2500
    assert (
        quote(ledger, start, end, 1, "2026-01-01T22:00:00+00:00")["total"]
        == 7 * 11900 - 7 * 1190 + 2000
    )
    at = "2026-12-01T00:00:00.000000+00:00"

    def run(kind, **args):
        return apply(tmp, "6499", kind, args, at)

    interval = dict(start=start, end=end)
    details = dict(**interval, guest_id=GUESTS[0], guests=1)
    run("block", **interval)
    errors = {"duplicate_identity": duplicate, "blocked": rejected(run, "book", **details)}
    run("unblock", **interval)
    a, b = [run("book", **dict(details, guest_id=g))["reservation_id"] for g in GUESTS[:2]]
    rates = dict(**interval, minimum=1, maximum=30, cents=9000, discount=0, cleaning=1000)
    errors["price_interval"] = rejected(run, "rate", **dict(rates, end=start))
    run("rate", **rates)
    barrier = Barrier(2)

    def race(doc, *args):
        event = change(doc, *args)
        barrier.wait(timeout=10)
        return event

    def confirm(k):
        try:
            run("confirm", reservation_id=k)
            return k
        except ValueError as exc:
            assert "changed" in str(exc)

    with patch("stays.change", race), ThreadPoolExecutor(2) as pool:
        winners = list(filter(None, pool.map(confirm, [a, b])))
    assert len(winners) == 1
    winner = winners[0]
    errors["overlap"] = rejected(run, "confirm", reservation_id=b if winner == a else a)
    errors["block_on_booking"] = rejected(run, "block", **interval)
    selected = {"reservation_id": winner}
    errors["overpayment"] = rejected(run, "charge", **selected, cents=before["total"] + 1)
    run("charge", **selected, cents=before["total"])
    errors["overrefund"] = rejected(run, "refund", **selected, cents=before["total"] + 1)
    run("refund", **selected, cents=before["total"])
    run("cancel", **selected)
    final = tmp.calendars.find_one({"_id": "6499"})
    assert quote(final, start, end)["total"] == 64000
    assert state(final)["bookings"][winner]["price"] == before
    result = op.portfolio(tmp, ledger["owner_id"], "2026-05-01", "2026-06-01")
    assert result["revenue_cents"] == 37700 and result["booked_nights"] == 3
    return errors


def check_es(prefix):
    person = op.es_record(PEOPLE_INDEX, GUESTS[0])["_source"]
    assert person["roles"] == ["reviewer"]
    assert op.validate_document(person["identity_document"]) == person["document_key"]
    assert all(o["raw"]["role"] == "reviewer" for o in person["observations"])
    for ix, name in [(prefix, "reviews"), (prefix + "-people", "people")]:
        cfg = read_json(ROOT / ("database/" + name + ".json"))
        cfg["settings"]["refresh_interval"] = "1s"
        es("PUT", ix, cfg)
    with patch.object(op, "INDEX", prefix), patch.object(op, "PEOPLE_INDEX", prefix + "-people"):
        es("PUT", prefix + "-people/_doc/" + GUESTS[0] + "?refresh=true", person)
        op.renew("es", GUESTS[0], dict(guest_document(9000001), expires_on="2040-01-01"))
        assert op.identify("es", person["document_key"])["previous_documents"]
        ratings = dict(cleanliness=4, location=5, communication=3)
        args = [GUESTS[0], "6499", "demo", "Quiet room"]
        errors = {
            "invalid_component": rejected(op.submit, *args, dict(ratings, location=8)),
            "missing_identity": rejected(op.submit, "", *args[1:], ratings),
        }
        errors["bad_publication"] = rejected(
            op.validate_chronology, {"date": "2026-02-31"}, "2026-10-10T00:00:00Z"
        )
        errors["early_edit"] = rejected(
            op.validate_chronology,
            {"changes": [{"at": "2026-10-11T00:00:00Z"}]},
            "2026-10-10T00:00:00Z",
        )
        review = op.submit(*args, ratings)
        errors["duplicate"] = rejected(op.submit, *args, ratings)
        key = review["review_id"]
        assert not op.trends("6499") and op.suspicious()["hits"]
        op.revise(key, "published")
        assert op.trends("6499")[0]["location"]["value"] == 5
        vector = [1.0] + [0.0] * 1023
        es("POST", prefix + "/_update/" + key + "?refresh=true", {"doc": {"embedding": vector}})
        with (
            patch.object(nlp, "INDEX", prefix),
            patch.object(nlp, "check_model"),
            patch("query_encoder.query_vector", return_value=vector),
            patch.object(ingest, "INDEX", prefix),
            patch.object(ingest, "PEOPLE_INDEX", prefix + "-people"),
            patch.object(ingest, "require_ready"),
        ):
            hit = ingest.search("quiet")[0]
            assert set(hit["person"]) <= {"person_id", "name"}
            assert hit["review"] == nlp.search("quiet", 1)[0]["review"]
            assert not {"changes", "observations", "embedding"} & hit["review"].keys()
            op.revise(key, "hidden")
            assert not ingest.search("quiet") and not nlp.search("quiet", 1)
            op.revise(key, "published")
        op.revise(key, "edit", person_id=GUESTS[0], comments="Busy street", components=ratings)
        stored = op.es_record(prefix, key)["_source"]
        assert (
            "embedding" not in stored
            and stored["changes"][-1]["previous"]["comments"] == "Quiet room"
        )
        op.revise(key, "hidden")
        assert not op.trends("6499")
        return errors


def run():
    token = uuid4().hex
    with mongo() as client:
        db = client[DATABASE]
        tmp = client["test_calendar_" + token]
        try:
            errors = check_mongo(db, tmp)
        finally:
            client.drop_database(tmp.name)
        assert db.calendars.count_documents({}) == db.accommodation.count_documents({})
        assert db.people.count_documents({"document_key": {"$exists": False}}) == 0
        result = dict(
            calendars=db.calendars.count_documents({}),
            persons=db.people.count_documents({}),
            completed=db.calendars.count_documents({"events.kind": "complete"}),
            mongo_rejections=errors,
            concurrent_winners=1,
        )
        reference = op.shortlist(db, as_of="2026-11-13T23:59:59+00:00")
        expected = sorted(
            (8000 + int(p["_id"]) % 70 * 100, p["_id"])
            for p in db.accommodation.find(
                {
                    "location.municipality": "Lisboa",
                    "capacity": {"$gte": 2},
                    "amenities": "Wifi",
                    "ratings.rating": {"$gte": 4.8},
                },
                {"_id": 1},
            )
            if int(p["_id"]) % 10 not in (0, 1)
        )
        assert reference["total"] == len(expected)
        assert [(x["price"]["total"], x["listing_id"]) for x in reference["results"]] == expected[
            :5
        ]
        result["shortlist"] = len(expected)
        result["guest_count"] = db.people.count_documents({"roles": "guest"})
        assert (
            db.calendars.count_documents({"events.kind": "complete"}) == result["guest_count"] - 2
        )
    prefix = "test-reviews-" + token
    try:
        result["es_rejections"] = check_es(prefix)
    finally:
        es("DELETE", prefix + "," + prefix + "-people?ignore_unavailable=true")
    for index, key in [(PEOPLE_INDEX, "document_key"), (INDEX, "reservation_id")]:
        count = es("GET", index + "/_count")["count"]
        assert (
            es("POST", index + "/_count", {"query": {"exists": {"field": key}}})["count"] == count
        )
        result[key] = count
    result["published"] = es(
        "POST", INDEX + "/_count", {"query": {"term": {"status": "published"}}}
    )["count"]
    save_json(ROOT / "evidence" / f"platform_{result['reservation_id']}.json", result)
    print(result)


if __name__ == "__main__":
    run()
