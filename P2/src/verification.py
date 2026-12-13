"""Cross-source stay verification. Return the decision without exposing identity documents."""

from datetime import date
import os
import requests
from pymongo.errors import PyMongoError
from mediator import SourceError
from urllib.parse import quote

from sources import database, elastic, index, mongo
from stays import state
from owners import validate_document
from rules import phone_value


def keys(person):
    return {
        validate_document(doc)
        for doc in [person["identity_document"], *person["previous_documents"]]
    }


def assess(review, booking, author, guest):
    if not booking or booking["status"] != "completed":
        return {"verified": False, "reason": "no completed stay"}
    if (
        review["status"] != "published"
        or not review["date"]
        or date.fromisoformat(review["date"]) < date.fromisoformat(booking["end"])
    ):
        return {"verified": False, "reason": "publication"}
    if not author or not guest or not keys(author).intersection(keys(guest)):
        return {"verified": False, "reason": "identity"}
    a = phone_value(author.get("phone"))
    b = phone_value(guest.get("phone_number"), guest.get("phone_country"))
    return {"verified": True, "phone_agreement": a == b if a and b else None}


def linked_review(review_id):
    people = os.environ.get("ES_PEOPLE_INDEX", "dmi-79189-v2-people")
    review = elastic("GET", index() + "/_doc/" + quote(review_id, safe=""))["_source"]
    with mongo() as client:
        db = database(client)
        ledger = db.calendars.find_one({"_id": review["listing_id"]})
        booking = state(ledger)["bookings"].get(review["reservation_id"]) if ledger else None
        if not booking:
            return {"verified": False, "reason": "no linked reservation"}
        guest = db.people.find_one({"_id": booking["guest_id"]})
        author = elastic("GET", people + "/_doc/" + quote(review["person_id"], safe=""))[
            "_source"
        ]
        return assess(review, booking, author, guest)


def verify(review_id):
    try:
        return linked_review(review_id)
    except requests.RequestException as exc:
        if exc.response is not None and exc.response.status_code == 404:
            raise ValueError("Check the requested review, account and index names") from exc
        raise SourceError("A1 failed during verification") from exc
    except PyMongoError as exc:
        raise SourceError("A2 failed during verification") from exc
