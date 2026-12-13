"""Local P1 commands. Each operation opens just one source."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from urllib.parse import quote as escape

from identity import GUESTS, credentials, guest_document
from owners import calendar, validate_document
from stays import apply, calendar_rows, day, moment, nights, quote, require, seeded, state
from support import DATABASE, INDEX, PEOPLE_INDEX, es, mongo, require_ready, writer_lock


def provision(db):
    """Populate the operational calendar once, immediately after a clean source load."""
    if "calendars" in db.list_collection_names():
        raise ValueError("Calendars already installed")
    db.create_collection(
        "calendars",
        validator={
            "$jsonSchema": {
                "required": ["_id", "owner_id", "capacity", "currency", "events", "version"],
                "properties": {
                    "version": {"bsonType": "int", "minimum": 0},
                    "currency": {"enum": ["EUR"]},
                    "events": {
                        "bsonType": "array",
                        "minItems": 2,
                        "items": {"bsonType": "object", "required": ["at", "kind"]},
                    },
                },
            }
        },
    )

    def guest(i, key):
        return dict(
            _id=key,
            person_id=key,
            name=f"Guest {i+1}",
            phone_country=None,
            phone_number=None,
            roles=["guest"],
            quality_flags=["missing_phone"],
            observed_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            resolution={},
            observations=[
                dict(
                    record_id="registration-" + key,
                    raw={"role": "guest", "phone": None},
                    flags=["missing_phone"],
                    occurrences=1,
                )
            ],
            **credentials(guest_document(i)),
        )

    guests = [guest(i, key) for i, key in enumerate(GUESTS)]
    batch = []
    for prop in db.accommodation.find({}, {"listing_id": 1, "capacity": 1, "owner_id": 1}).sort(
        "_id", 1
    ):
        key = prop["listing_id"]
        guest_id = "P" + sha256(("guest:" + key).encode()).hexdigest()[:24]
        ledger = seeded(prop, None if key == "6499" else guest_id)
        if key != "6499" and any(e["kind"] == "book" for e in ledger["events"]):
            guests.append(guest(len(guests), guest_id))
        batch.append(ledger)
        if len(batch) == 500:
            db.calendars.insert_many(batch)
            batch = []
    if batch:
        db.calendars.insert_many(batch)
    db.people.insert_many(guests)
    db.calendars.create_index("owner_id")
    db.calendars.create_index("events.reservation_id")
    return {"calendars": db.calendars.count_documents({})}


def portfolio(db, owner_id, start, end, as_of=None):
    """Revenue is net settled cash for completed stays checking out in the period."""
    nights(start, end)
    booked = offered = revenue = published = reservations = 0
    for ledger in db.calendars.find({"owner_id": owner_id}):
        s = state(ledger, as_of)
        published += s["status"] == "active"
        for row in calendar_rows(s, start, end):
            booked += row["status"] in ("confirmed", "completed")
            offered += row["status"] in ("available", "confirmed", "completed")
        for b in s["bookings"].values():
            if b["status"] in ("confirmed", "completed") and start <= b["end"] < end:
                reservations += 1
                if b["status"] == "completed":
                    revenue += b["paid"]
    return dict(
        owner_id=owner_id,
        active=bool(published or reservations),
        published=published,
        reservations=reservations,
        booked_nights=booked,
        offered_nights=offered,
        occupancy=booked / offered if offered else None,
        revenue_cents=revenue,
    )


def shortlist(
    db, start="2027-01-15", end="2027-01-16", guests=2, ceiling=15000, page=1, size=5, as_of=None
):
    """Filter local inventory and rank by binding stay price in cents."""
    import heapq

    nights(start, end)
    require(
        type(guests) is int and guests > 0 and page >= 1 and 1 <= size <= 100,
        "Invalid page or guests",
    )
    eligible = set(
        db.accommodation.distinct(
            "listing_id",
            {
                "location.municipality": "Lisboa",
                "capacity": {"$gte": guests},
                "amenities": "Wifi",
                "ratings.rating": {"$gte": 4.8},
            },
        )
    )
    count = 0

    def matches():
        nonlocal count
        for ledger in db.calendars.find({"_id": {"$in": sorted(eligible)}}):
            try:
                price = quote(ledger, start, end, guests, as_of)
            except ValueError:
                continue
            if price["total"] <= ceiling:
                count += 1
                yield dict(listing_id=ledger["_id"], price=price)

    rows = heapq.nsmallest(
        page * size, matches(), key=lambda r: (r["price"]["total"], r["listing_id"])
    )
    return dict(total=count, results=rows[(page - 1) * size :])


def available(db, start, end, guests, as_of=None):
    nights(start, end)
    require(type(guests) is int and guests > 0, "Party size")
    found = []
    for ledger in db.calendars.find({"capacity": {"$gte": guests}}).sort("_id", 1):
        try:
            price = quote(ledger, start, end, guests, as_of)
        except ValueError:
            continue
        found.append({"listing_id": ledger["_id"], "price": price})
        if len(found) == 10:
            break
    return found


def es_record(index, key):
    return es("GET", index + "/_doc/" + escape(key, safe=""))


def update(index, hit, body):
    path = (
        index
        + "/_update/"
        + escape(hit["_id"], safe="")
        + f"?if_seq_no={hit['_seq_no']}&if_primary_term={hit['_primary_term']}&refresh=true"
    )
    return es("POST", path, body)


def identify(source, key, db=None):
    require(isinstance(key, str), "Invalid document key")
    if source == "mdb":
        return db.people.find_one({"document_keys": key})
    hits = es(
        "POST", PEOPLE_INDEX + "/_search", {"size": 2, "query": {"term": {"document_keys": key}}}
    )["hits"]["hits"]
    require(len(hits) <= 1, "Ambiguous document")
    return hits[0]["_source"] if hits else None


def renew(source, person_id, document, db=None):
    key = validate_document(document)
    require(
        calendar(document["expires_on"]) >= datetime.now(timezone.utc).date(), "Expired replacement"
    )
    require(isinstance(person_id, str), "Invalid account")
    require(identify(source, key, db) is None, "Document already assigned")
    if source == "mdb":
        person = db.people.find_one({"_id": person_id})
    else:
        hit = es_record(PEOPLE_INDEX, person_id)
        person = hit["_source"]
    require(person, "Unknown person")
    require(
        calendar(document["expires_on"]) > calendar(person["identity_document"]["expires_on"]),
        "Renewal must extend validity",
    )
    fields = credentials(document)
    fields["previous_documents"] = person["previous_documents"] + [
        dict(person["identity_document"], replaced_at=moment())
    ]
    fields["document_keys"] += person["document_keys"]
    if source == "mdb":
        changed = db.people.update_one(
            {"_id": person_id, "document_key": person["document_key"]}, {"$set": fields}
        )
        require(changed.modified_count, "Person changed")
    else:
        update(PEOPLE_INDEX, hit, {"doc": fields})
    return fields


def validate_content(text, components):
    require(isinstance(text, str) and text.strip(), "Missing text")
    require(
        isinstance(components, dict)
        and set(components) == {"cleanliness", "location", "communication"}
        and all(type(v) is int and 1 <= v <= 5 for v in components.values()),
        "Invalid rating",
    )
    return dict(
        comments=text, components=components, review_score=round(sum(components.values()) / 3, 2)
    )


def submit(person_id, listing_id, reservation_id, comments, components):
    require(
        all(isinstance(x, str) and x.strip() for x in (listing_id, reservation_id, person_id)),
        "Missing reference",
    )
    content = validate_content(comments, components)
    person = es_record(PEOPLE_INDEX, person_id)["_source"]
    require(
        validate_document(person["identity_document"]) == person["document_key"], "Invalid identity"
    )
    require(
        calendar(person["identity_document"]["expires_on"]) >= datetime.now(timezone.utc).date(),
        "Expired identity",
    )
    require(
        not es("POST", INDEX + "/_count", {"query": {"term": {"reservation_id": reservation_id}}})[
            "count"
        ],
        "Reservation already reviewed",
    )
    key = "live-" + sha256(reservation_id.encode()).hexdigest()
    at = moment()[:19] + "Z"
    doc = dict(
        review_id=key,
        person_id=person_id,
        listing_id=listing_id,
        reservation_id=reservation_id,
        status="pending",
        origin="platform",
        date=None,
        observed_at=at,
        quality_flags=[],
        resolution={},
        observations=[],
        changes=[{"action": "submitted", "at": at}],
        **content,
    )
    es("PUT", INDEX + "/_create/" + key + "?refresh=true", doc)
    return doc


def validate_chronology(doc, at):
    now = datetime.fromisoformat(at.replace("Z", "+00:00"))
    require(now.tzinfo is not None, "UTC offset required")
    if doc.get("date"):
        require(day(doc["date"]) <= now.date(), "Publication in future")
    if doc.get("changes"):
        last = datetime.fromisoformat(doc["changes"][-1]["at"].replace("Z", "+00:00"))
        require(last <= now, "Modification before last change")


def revise(review_id, action, **args):
    hit = es_record(INDEX, review_id)
    doc = hit["_source"]
    at = moment()
    if action == "edit":
        require(args.pop("person_id") == doc["person_id"], "Wrong author")
        fields = validate_content(args["comments"], args["components"])
        fields.update(status="pending")
    else:
        require(action in ("published", "hidden", "rejected"), "Unknown decision")
        require(
            action != "published" or bool(doc.get("comments") and doc["comments"].strip()),
            "Missing text",
        )
        fields = dict(status=action)
        if action == "published" and not doc.get("date"):
            fields["date"] = at[:10]
    validate_chronology(doc, at)
    previous = {k: doc.get(k) for k in ("status", "date", "components", "comments", "review_score")}
    event = dict(action=action, at=at, previous=previous)
    script = """ctx._source.changes.add(params.event);
        ctx._source.putAll(params.fields);
        if (params.event.action == 'edit') {
          ctx._source.remove('embedding'); ctx._source.remove('embedding_status');
        }"""
    update(INDEX, hit, {"script": {"source": script, "params": {"event": event, "fields": fields}}})
    return fields


def trends(listing_id):
    metrics = {
        k: {"avg": {"field": "components." + k}}
        for k in ("cleanliness", "communication", "location")
    }
    return es(
        "POST",
        INDEX + "/_search",
        {
            "size": 0,
            "query": {
                "bool": {
                    "filter": [
                        {"term": {"status": "published"}},
                        {"term": {"listing_id": listing_id}},
                    ]
                }
            },
            "aggs": {
                "months": {
                    "date_histogram": {
                        "field": "date",
                        "calendar_interval": "month",
                        "min_doc_count": 1,
                    },
                    "aggs": metrics,
                }
            },
        },
    )["aggregations"]["months"]["buckets"]


def suspicious():
    return es(
        "POST",
        INDEX + "/_search",
        {
            "size": 10,
            "_source": ["review_id", "quality_flags", "status"],
            "query": {
                "bool": {
                    "should": [
                        {
                            "terms": {
                                "quality_flags": [
                                    "changed_comments",
                                    "changed_review_score",
                                    "exact_duplicate_observation",
                                    "invalid_date",
                                    "missing_name",
                                    "invalid_review_score",
                                    "invalid_phone",
                                ]
                            }
                        },
                        {"term": {"status": "pending"}},
                    ]
                }
            },
        },
    )["hits"]


def execute(source, action, params, db=None):
    if action == "identify":
        return identify(source, db=db, **params)
    if action == "renew":
        return renew(source, db=db, **params)
    if source == "es":
        if action == "review":
            doc = es_record(INDEX, params["review_id"])["_source"]
            doc.pop("embedding", None)
            return doc
        return {"submit": submit, "revise": revise, "trends": trends, "suspicious": suspicious}[
            action
        ](**params)
    if action == "install":
        return provision(db)
    if "as_of" in params:
        params["as_of"] = day(params["as_of"]).isoformat() + "T23:59:59.999999+00:00"
    if action == "shortlist":
        return shortlist(db, **params)
    if action == "available":
        return available(db, **params)
    if action == "portfolio":
        return portfolio(db, **params)
    listing = params.pop("listing_id")
    require(isinstance(listing, str), "Invalid listing")
    if action in ("history", "calendar", "quote"):
        ledger = db.calendars.find_one({"_id": listing})
        require(ledger, "Unknown property")
        if action == "history":
            return ledger
        if action == "quote":
            return quote(ledger, **params)
        return list(calendar_rows(state(ledger, params.pop("as_of", None)), **params))
    return apply(db, listing, action, params)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["mdb", "es"])
    parser.add_argument("operation")
    parser.add_argument("payload", nargs="?", default="{}", help="JSON object or @filename")
    args = parser.parse_args()
    from support import read_json

    data = read_json(args.payload[1:]) if args.payload.startswith("@") else json.loads(args.payload)
    require_ready("es" if args.source == "es" else "mongo")
    with writer_lock("writer.lock" if args.source == "es" else "platform-mdb.lock"):
        if args.source == "mdb":
            with mongo() as client:
                result = execute("mdb", args.operation, data, client[DATABASE])
        else:
            result = execute("es", args.operation, data)
    print(json.dumps(result, indent=2, default=str))
