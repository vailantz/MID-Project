"""Prepare owner identities and dated activity/document assessments."""

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import re

from support import DATA, ROOT, REPORTS, checksum, read_json, save_json

SINCE = "2025-01-01"
AS_OF = "2026-11-13"
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def calendar(value):
    """Document dates have a separate 1900–2199 domain."""
    if isinstance(value, datetime):
        value = value.date().isoformat()
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
    ):
        raise ValueError("Use a calendar date in YYYY-MM-DD format")
    result = date.fromisoformat(value)
    if not 1900 <= result.year <= 2199:
        raise ValueError("Document date outside 1900–2199")
    return result


def cc_valid(number):
    if not isinstance(number, str) or not re.fullmatch(
        r"[0-9]{9}[A-Z0-9]{2}[0-9]", number
    ):
        return False
    total = 0
    for i, char in enumerate(reversed(number)):
        value = ALPHABET.index(char) * (2 if i % 2 else 1)
        total += value - 9 if i % 2 and value >= 10 else value
    return total % 10 == 0


def identity_document(index, portuguese, expires):
    if portuguese:
        digits = f"{10000000 + index:08}"
        civil_check = (
            11 - sum(int(c) * (9 - i) for i, c in enumerate(digits)) % 11
        ) % 10
        prefix = digits + str(civil_check) + "ZZ"
        number = next(prefix + str(i) for i in range(10) if cc_valid(prefix + str(i)))
    else:
        number = f"{900000000 + index:09}"
    return {
        "issuing_country": "PT" if portuguese else "GB",
        "type": "CC" if portuguese else "PASSPORT",
        "number": number,
        "nationality": "Portuguese" if portuguese else "British",
        "expires_on": expires,
        "is_synthetic": True,
    }


def validate_document(document):
    if not isinstance(document, dict):
        raise ValueError("Missing owner identification document")
    country, kind, number = (
        document.get(k) for k in ("issuing_country", "type", "number")
    )
    valid = (
        country == "PT"
        and kind == "CC"
        and document.get("nationality") == "Portuguese"
        and cc_valid(number)
    ) or (
        country == "GB"
        and kind == "PASSPORT"
        and document.get("nationality") == "British"
        and isinstance(number, str)
        and re.fullmatch(r"[0-9]{9}", number)
    )
    if not valid or document.get("is_synthetic") is not True:
        raise ValueError("Invalid or unlabelled synthetic owner document")
    calendar(document.get("expires_on"))
    return f"{country}:{kind}:{number}"


def property_hosts(properties):
    hosts = {}
    for p in properties:
        listing, person = p["listing_id"], p["host_person_id"]
        if listing in hosts and hosts[listing] != person:
            raise ValueError("Conflicting owner for accommodation " + listing)
        hosts[listing] = person
    return hosts


def listing_status(listing):
    if listing == "6499":
        return "active"
    bucket = int(listing) % 10
    return {0: "archived", 1: "suspended"}.get(bucket, "active")


def activity_from_files():
    """Dated opening balance from A2 alone. Live activity uses the booking ledger."""
    hosts = property_hosts(read_json(DATA / "79189_2.json"))
    return hosts, {key: {"published_count": 1, "last_published_on": "2026-01-01"}
                   for key in hosts if listing_status(key) == "active"}


def nif_digit(prefix):
    total = sum(int(d) * weight for d, weight in zip(prefix, range(9, 1, -1)))
    remainder = total % 11
    return "0" if remainder < 2 else str(11 - remainder)


def simulated_nif(index):
    prefix = str(21000000 + index)
    number = prefix + nif_digit(prefix)
    case = index % 200
    if case == 195:
        return None
    if case == 196:
        return number[:5]
    if case == 197:
        return prefix + str((int(number[-1]) + 1) % 10)
    if case == 199:
        return simulated_nif(index - 1)
    return number


def fiscal_values(raw, counts):
    """Both claimants retain their raw number when a fiscal identity is disputed."""
    if raw is None or raw == "":
        return None, "missing_nif"
    if not isinstance(raw, str) or not re.fullmatch(r"[123][0-9]{8}", raw):
        return None, "invalid_format"
    if raw[-1] != nif_digit(raw[:8]):
        return None, "invalid_checksum"
    if counts[raw] > 1:
        return None, "duplicate_nif"
    return raw, None


def generate(hosts, listing_activity):
    by_person = defaultdict(list)
    for listing, person in hosts.items():
        by_person[person].append(listing)
    ranked = sorted(
        by_person, key=lambda p: sha256(("owner:" + p).encode()).hexdigest()
    )
    pt = set(ranked[: round(len(ranked) * 6693 / 9484)])
    facts = {}
    for person, listings in by_person.items():
        dates = [
            listing_activity.get(k, {}).get("last_published_on") for k in listings
        ]
        dates = [d[:10] for d in dates if d]
        facts[person] = {
            "accommodation_count": len(listings),
            "published_count": sum(
                listing_activity.get(k, {}).get("published_count", 0)
                for k in listings
            ),
            "last_published_on": max(dates, default=None),
            "period_start": SINCE,
            "assessment_date": AS_OF,
        }
    active = [p for p in ranked if facts[p]["published_count"] > 0]
    inactive = [p for p in ranked if facts[p]["published_count"] == 0]
    expired = set(
        active[: min(30, len(active))] + inactive[: round(len(inactive) * 357 / 1664)]
    )
    records = []
    numbers = [simulated_nif(i) for i in range(len(ranked))]
    counts = Counter(numbers)
    for i, person in enumerate(ranked):
        nif, issue = fiscal_values(numbers[i], counts)
        expiry = calendar(AS_OF) + timedelta(
            days=-(i % 365 + 1) if person in expired else 365 + i % 1825
        )
        document = identity_document(i, person in pt, expiry.isoformat())
        owner = {
            "_id": "O" + person[1:],
            "owner_id": "O" + person[1:],
            "person_id": person,
            "document_key": validate_document(document),
            "identity_document": document,
            "fiscal": {"country": "PT", "raw": numbers[i], "nif": nif,
                       "issue": issue, "is_synthetic": True},
            "billing": {"currency": "EUR", "email": f"host{i}@example.invalid",
                        "payout_reference": f"SIM-{i:05d}"},
            "activity": facts[person],
            "active": facts[person]["published_count"] > 0,
            "documentation_up_to_date": person not in expired,
            "needs_renewal": person in expired,
            "reference_dates": {"activity_as_of": AS_OF, "status_as_of": AS_OF},
        }
        records.append(owner)
    validate_owners(records, hosts)
    return records


def validate_owners(records, hosts):
    seen_person, seen_owner, seen_document = set(), set(), set()
    property_counts = Counter(hosts.values())
    counts = Counter(o["fiscal"]["raw"] for o in records if isinstance(o["fiscal"]["raw"], str))
    for owner in records:
        fiscal = owner["fiscal"]
        if (fiscal["country"] != "PT" or fiscal["is_synthetic"] is not True
                or (fiscal["nif"], fiscal["issue"]) != fiscal_values(fiscal["raw"], counts)):
            raise ValueError("Inconsistent fiscal record")
        key = validate_document(owner.get("identity_document"))
        person = owner["person_id"]
        if not isinstance(person, str) or not re.fullmatch(r"P[0-9a-f]{24}", person):
            raise ValueError("Invalid owner person reference")
        if owner["owner_id"] != "O" + person[1:] or owner["_id"] != owner["owner_id"]:
            raise ValueError("Owner identity disagrees with person")
        if (
            person in seen_person
            or key in seen_document
            or owner["owner_id"] in seen_owner
        ):
            raise ValueError("Repeated or inconsistent owner/document identity")
        seen_person.add(person)
        seen_owner.add(owner["owner_id"])
        seen_document.add(key)
        a = owner["activity"]
        start, end = calendar(a["period_start"]), calendar(a["assessment_date"])
        latest = (
            calendar(a["last_published_on"])
            if a["last_published_on"]
            else None
        )
        count = a["published_count"]
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError("Invalid owner activity count")
        if (
            start > end
            or (latest and latest > end)
            or ((count > 0) != (latest is not None and start <= latest <= end))
        ):
            raise ValueError("Contradictory owner activity dates")
        if calendar(owner["reference_dates"]["activity_as_of"]) != end:
            raise ValueError("Owner assessment dates differ")
        if a["accommodation_count"] != property_counts[person]:
            raise ValueError("Owner property count disagrees")
        if key != owner["document_key"] or owner["active"] != (
            a["published_count"] > 0
        ):
            raise ValueError("Contradictory owner state")
        current = calendar(owner["identity_document"]["expires_on"]) >= calendar(
            owner["reference_dates"]["status_as_of"]
        )
        if owner["documentation_up_to_date"] != current or owner["needs_renewal"] != (
            not current
        ):
            raise ValueError("Contradictory document state")
    if seen_person != set(hosts.values()):
        raise ValueError("Missing or unexpected owner")


def prepare(listing_activity=None):
    if listing_activity is None:
        hosts, listing_activity = activity_from_files()
    else:
        hosts = property_hosts(read_json(DATA / "79189_2.json"))
    records = generate(hosts, listing_activity)
    save_json(DATA / "owners.json", records)
    report = {
        "status": "PASS",
        "owners": len(records),
        "fiscal": dict(Counter(o["fiscal"]["issue"] or "accepted" for o in records)),
        "activity_since": SINCE,
        "assessed_on": AS_OF,
        "prepared_at": datetime.now(timezone.utc).isoformat(),
        "nationalities": dict(
            Counter(o["identity_document"]["nationality"] for o in records)
        ),
        "states": dict(
            Counter(
                ("active" if o["active"] else "inactive")
                + ("_expired" if o["needs_renewal"] else "_current")
                for o in records
            )
        ),
        "source_sha256": {
            name: checksum(DATA / name) for name in ("79189_2.json",)
        },
        "owners_sha256": checksum(DATA / "owners.json"),
        "generated_fields": [
            "synthetic owner identification and Portuguese NIF",
            "expiry lifecycle",
            "dated owner activity",
        ],
    }
    save_json(REPORTS / "owners_preparation.json", report)
    return records


def load_prepared():
    records = read_json(DATA / "owners.json")
    hosts = property_hosts(read_json(DATA / "79189_2.json"))
    validate_owners(records, hosts)
    report = read_json(REPORTS / "owners_preparation.json")
    if report.get("status") != "PASS" or report["owners_sha256"] != checksum(
        DATA / "owners.json"
    ):
        raise ValueError("Owner preparation is incomplete or its input changed")
    if report["source_sha256"] != {
        name: checksum(DATA / name) for name in ("79189_2.json",)
    }:
        raise ValueError("Owners were prepared from another input generation")
    return records


def bson_owner(owner):
    d = deepcopy(owner)
    for block, fields in [
        ("identity_document", ["expires_on"]),
        ("activity", ["last_published_on", "period_start", "assessment_date"]),
        ("reference_dates", ["activity_as_of", "status_as_of"]),
    ]:
        for field in fields:
            value = d[block][field]
            d[block][field] = (
                datetime.combine(calendar(value), datetime.min.time(), timezone.utc)
                if value
                else None
            )
    return d


def document_status(owner, as_of=None):
    result = deepcopy(owner)
    at = calendar(as_of or date.today().isoformat())
    current = calendar(result["identity_document"]["expires_on"]) >= at
    result.update(documentation_up_to_date=current, needs_renewal=not current)
    result["reference_dates"]["status_as_of"] = at.isoformat()
    return result


def read_owners(database, as_of=None, renewal_only=False, owner_id=None, nif=None, fiscal_issues=False):
    state = database.state.find_one({"_id": "ingestion"}) or {}
    if state.get("owner_schema_version") != 2:
        raise RuntimeError("Load the Owner model with align_owners.py first")
    at = calendar(as_of or date.today().isoformat()).isoformat()
    query = {"owner_id": owner_id} if owner_id else {}
    result = []
    if nif is not None:
        if fiscal_values(nif, Counter())[1]:
            raise ValueError("Expected a nine-digit personal NIF with a valid check digit")
        query["fiscal.nif"] = {"$eq": nif, "$type": "string"}
    if fiscal_issues:
        query["fiscal.issue"] = {"$ne": None}
    from stays import state
    active = set()
    for c in database.calendars.find(query if owner_id else {}, {"owner_id":1,"events":1}):
        current = state(c, at + "T23:59:59.999999+00:00")
        if current["status"] == "active" or any(
                b["status"] in ("confirmed", "completed") and b["end"] >= at[:4]+"-01-01"
                for b in current["bookings"].values()):
            active.add(c["owner_id"])
    for owner in database.owners.find(query).sort("owner_id", 1):
        person = database.people.find_one({"person_id":owner["person_id"]})
        document = next((old for old in person["previous_documents"] if old["replaced_at"][:10] > at),
                        person["identity_document"])
        owner.update(identity_document=document, document_key=validate_document(document),
                     active=owner["owner_id"] in active, active_on=at)
        owner = document_status(owner, at)
        if renewal_only and not (owner["active"] and owner["needs_renewal"]):
            continue
        result.append(
            {
                "owner": owner,
                "person": person,
                "accommodations": list(
                    database.accommodation.find(
                        {"owner_id": owner["owner_id"]},
                        {
                            "listing_id": 1,
                            "name": 1,
                            "host_person_id": 1,
                            "owner_id": 1,
                        },
                    )
                ),
            }
        )
    return result
