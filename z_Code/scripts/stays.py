"""One revisioned calendar per property. Money is always in euro cents."""

from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from identity import GUESTS
from owners import listing_status


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def moment():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def day(value):
    d = date.fromisoformat(value)
    require(d.isoformat() == value, "Use YYYY-MM-DD")
    return d


def nights(start, end):
    first = day(start)
    length = (day(end) - first).days
    require(0 < length <= 366, "Use a positive interval of at most 366 nights")
    return [(first + timedelta(days=n)).isoformat() for n in range(length)]


def covers(row, when):
    return row["start"] <= when < row["end"]


def seeded(prop, guest=None):
    key = prop["listing_id"]
    price = 6000 + int(key) % 70 * 100
    opened = "2026-01-01T00:00:00.000000+00:00"
    ledger = dict(
        _id=key,
        owner_id=prop["owner_id"],
        capacity=prop.get("capacity"),
        version=0,
        currency="EUR",
        events=[
            dict(kind="status", at=opened, status=listing_status(key)),
            dict(
                kind="rate",
                at=opened,
                start="2026-01-01",
                end="2031-01-01",
                cents=price,
                cleaning=2000,
                minimum=1,
                maximum=30,
                discount=10,
            ),
            dict(
                kind="rate",
                at="2026-01-02T00:00:00.000000+00:00",
                start="2027-07-01",
                end="2027-09-01",
                cents=price + 3000,
                cleaning=2500,
                minimum=2,
                maximum=28,
                discount=5,
            ),
        ],
    )
    if listing_status(key) == "active" and prop.get("capacity"):
        if int(key) % 7 == 0:
            ledger["events"].append(
                dict(
                    kind="block",
                    start="2026-03-01",
                    end="2026-03-06",
                    at="2026-02-01T00:00:00.000000+00:00",
                )
            )
        if int(key) % 4 == 0 or key == "6499":
            guest = guest or GUESTS[1]
            stay = dict(
                start="2026-05-01",
                end="2026-05-04",
                guests=1,
                guest_id=guest,
                reservation_id="stay-" + key,
            )
            for i, action in enumerate(("book", "confirm", "charge", "complete")):
                at = f"2026-04-0{i+1}" if i < 3 else "2026-05-04"
                args = stay if not i else dict(reservation_id=stay["reservation_id"])
                if action == "charge":
                    args.update(cents=3 * price + 2000, payment_id="pay-" + key)
                change(ledger, action, args, at + "T12:00:00.000000+00:00")
    return ledger


def state(ledger, as_of=None):
    """Replay the recorded actions up to a UTC instant."""
    result = dict(status="archived", rates=[], blocks=[], bookings={}, payments=[])
    for e in ledger["events"]:
        if as_of and e["at"] > as_of:
            break
        kind = e["kind"]
        if kind == "status":
            result["status"] = e["status"]
        elif kind == "rate":
            result["rates"].append(e)
        elif kind in ("block", "unblock"):
            result["blocks"].append(e)
        elif kind == "book":
            result["bookings"][e["reservation_id"]] = dict(e, status="pending", paid=0)
        else:
            booking = result["bookings"][e["reservation_id"]]
            if kind in ("charge", "refund"):
                result["payments"].append(e)
                booking["paid"] += e["cents"] if kind == "charge" else -e["cents"]
            else:
                booking["status"] = {
                    "confirm": "confirmed",
                    "complete": "completed",
                    "cancel": "cancelled",
                }[kind]
    return result


def night_status(s, when):
    booked = next(
        (
            b
            for b in s["bookings"].values()
            if b["status"] in ("confirmed", "completed") and covers(b, when)
        ),
        None,
    )
    if booked:
        return booked["status"]
    if s["status"] != "active":
        return s["status"]
    if next((e["kind"] for e in reversed(s["blocks"]) if covers(e, when)), None) == "block":
        return "blocked"
    return "available"


def calendar_rows(s, start, end):
    for d in nights(start, end):
        rate = next((r for r in reversed(s["rates"]) if covers(r, d)), None)
        yield dict(date=d, status=night_status(s, d) if rate else "unpriced", rate=rate)


def quote(ledger, start, end, guests=1, as_of=None):
    require(type(guests) is int and 0 < guests <= (ledger["capacity"] or 0), "Capacity")
    rows = list(calendar_rows(state(ledger, as_of), start, end))
    require(all(r["status"] == "available" for r in rows), "Unavailable night")
    require(
        all(r["rate"]["minimum"] <= len(rows) <= r["rate"]["maximum"] for r in rows), "Stay length"
    )
    prices = [r["rate"]["cents"] for r in rows]
    discount = (
        sum((p * r["rate"]["discount"] + 50) // 100 for p, r in zip(prices, rows))
        if len(rows) >= 7
        else 0
    )
    fee = rows[0]["rate"]["cleaning"]
    return dict(
        currency="EUR",
        nightly=prices,
        discount=discount,
        cleaning=fee,
        total=sum(prices) - discount + fee,
    )


def change(ledger, kind, args, at):
    """Validate a command before appending events. Confirmation is the allocation point."""
    require(at >= ledger["events"][-1]["at"], "Out-of-order event")
    s = state(ledger)
    today = at[:10]
    fields = {
        "rate": "start end cents cleaning minimum maximum discount",
        "block": "start end",
        "unblock": "start end",
        "status": "status",
        "book": "reservation_id guest_id start end guests",
        "charge": "reservation_id payment_id cents",
        "refund": "reservation_id payment_id cents",
        "confirm": "reservation_id",
        "cancel": "reservation_id",
        "complete": "reservation_id",
    }
    require(kind in fields and set(args) == set(fields[kind].split()), "Unexpected fields")
    e = dict(args, kind=kind, at=at)
    if kind == "status":
        require(e["status"] in ("active", "suspended", "archived"), "Listing status")
    elif kind in ("block", "unblock", "rate"):
        dates = nights(e["start"], e["end"])
        require(e["start"] >= today, "Past interval")
        if kind == "block":
            require(
                all(night_status(s, d) not in ("confirmed", "completed") for d in dates),
                "Reserved night",
            )
        elif kind == "rate":
            require(
                all(
                    type(e[k]) is int
                    for k in ("minimum", "maximum", "cents", "cleaning", "discount")
                )
                and 1 <= e["minimum"] <= e["maximum"] <= 366
                and e["cents"] > 0
                and e["cleaning"] >= 0
                and 0 <= e["discount"] < 100,
                "Invalid price rule",
            )
    elif kind == "book":
        require(e["reservation_id"] not in s["bookings"] and e["start"] >= today, "Invalid booking")
        e["price"] = quote(ledger, e["start"], e["end"], e["guests"])
    else:
        b = s["bookings"].get(e["reservation_id"])
        require(b is not None, "Unknown reservation")
        if kind == "confirm":
            require(b["status"] == "pending" and today <= b["start"], "Cannot confirm")
            require(
                all(night_status(s, d) == "available" for d in nights(b["start"], b["end"])),
                "Unavailable night",
            )
        elif kind == "cancel":
            require(
                b["status"] in ("pending", "confirmed") and today <= b["start"] and not b["paid"],
                "Cancellation requires zero balance before the stay",
            )
        elif kind == "complete":
            require(
                b["status"] == "confirmed"
                and today >= b["end"]
                and b["paid"] == b["price"]["total"],
                "Checkout and full payment required",
            )
        else:
            require(
                b["status"] == "confirmed" or (kind == "refund" and b["status"] == "completed"),
                "Payment status",
            )
            limit = b["paid"] if kind == "refund" else b["price"]["total"] - b["paid"]
            require(type(e["cents"]) is int and 0 < e["cents"] <= limit, "Invalid amount")
            require(
                all(p["payment_id"] != e["payment_id"] for p in s["payments"]), "Duplicate payment"
            )
            e["status"] = "settled"
    ledger["events"].append(e)
    ledger["version"] += 1
    return e


def apply(db, listing, action, args, at=None):
    ledger = db.calendars.find_one({"_id": listing})
    require(ledger, "Unknown listing")
    if action == "book":
        require(isinstance(args["guest_id"], str), "Invalid guest")
        person = db.people.find_one({"_id": args["guest_id"], "roles": "guest"})
        require(person, "Unknown guest")
        require(
            person["identity_document"]["expires_on"] >= (at or moment())[:10], "Expired guest ID"
        )
        args = dict(args, reservation_id=uuid4().hex)
    if action in ("charge", "refund"):
        args = dict(args, payment_id=uuid4().hex)
    version = ledger["version"]
    event = change(ledger, action, args, at or moment())
    result = db.calendars.update_one(
        {"_id": listing, "version": version}, {"$push": {"events": event}, "$inc": {"version": 1}}
    )
    require(result.modified_count == 1, "Calendar changed. Recheck availability.")
    return event
