"""Generate a small P2 scenario alongside P1. Only the reserved demo names can be reset."""

import argparse
import os
import requests
from pathlib import Path
import sys
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sources
from identity import GUESTS, credentials, guest_document
from stays import seeded

REVIEWS = "p2-demo-reviews"
PEOPLE = "p2-demo-people"
DATABASE = "p2_demo_lisbon"


def reset(client):
    client.drop_database(DATABASE)
    sources.elastic("DELETE", REVIEWS + "," + PEOPLE + "?ignore_unavailable=true")


def create(client):
    db = client[DATABASE]
    places = sorted(sources.sites())
    if len(places) != 130:
        raise ValueError("Expected the P1 Lisbon catalogue")
    if DATABASE in client.list_database_names():
        raise ValueError("Demo exists. Use reset first.")
    for name, file in [(REVIEWS, "reviews"), (PEOPLE, "people")]:
        mapping = json.loads(
            (sources.ROOT.parent / "z_Code/database" / (file + ".json")).read_text()
        )
        mapping["settings"]["refresh_interval"] = "1s"
        sources.elastic("PUT", name, mapping)
    for i, guest in enumerate(GUESTS):
        profile = dict(person_id=guest, **credentials(guest_document(i)))
        number = f"91000000{i}"
        sources.elastic(
            "PUT",
            PEOPLE + "/_doc/" + guest,
            dict(profile, phone="+351 " + number, roles=["reviewer"]),
        )
        db.people.insert_one(
            dict(
                profile, _id=guest, phone_country="Portugal", phone_number=number, roles=["guest"]
            )
        )

    # Anchor a pair of apartments near every cultural record. Vary capacity, rates and evidence.
    bulk = []
    for n in range(2 * len(places) + 1):
        key = "6499" if not n else str(900000 + n * 10 + 2 + n % 8)
        if n:
            site = places[(n - 1) // 2]
            lat, lon = site[-2] + (0.00035 if n % 2 else -0.00035), site[-1]
            area = None if n % 10 == 0 else f"Demo zone {n%6}"
        else:
            lat, lon, area = 38.6975, -9.19768, "Belm"
        doc = dict(
            _id=key,
            listing_id=key,
            owner_id="demo-host-" + key,
            name=f"Flat {n}",
            capacity=4 if n % 3 != 1 else 2,
            amenities=["Wifi"],
            location=dict(municipality="Lisboa", latitude=lat, longitude=lon, neighbourhood=area),
        )
        db.accommodation.insert_one(doc)
        db.calendars.insert_one(seeded(doc))
        for i, text in enumerate(
            [
                "Quiet room by the window.",
                "Peaceful at night.",
                "Excellent food." if n % 3 else "Good light.",
            ]
        ):
            rid = f"demo-{key}-{i}"
            review = dict(
                listing_id=key,
                person_id=GUESTS[(i + 1) % 3],
                review_id=rid,
                reservation_id="stay-6499" if not n and not i else "external-" + rid,
                status="published",
                date=f"2026-09-{10+i}",
                comments=text,
                review_score=3 + i,
            )
            bulk.extend([{"create": {"_id": rid}}, review])
    response = requests.post(
        os.environ.get("ES_URL", "http://127.0.0.1:9200").rstrip("/")
        + "/"
        + REVIEWS
        + "/_bulk?refresh=true",
        timeout=60,
        headers={"Content-Type": "application/x-ndjson"},
        data="".join(json.dumps(row) + "\n" for row in bulk),
    )
    response.raise_for_status()
    if response.json()["errors"]:
        raise RuntimeError("Demo review import failed")
    sources.elastic("POST", PEOPLE + "/_refresh")
    print(f"Loaded {len(bulk)//2} reviews and {db.calendars.count_documents({})} calendars")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "reset"))
    args = parser.parse_args()
    with sources.mongo() as client:
        (create if args.action == "create" else reset)(client)
