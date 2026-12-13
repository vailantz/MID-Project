"""Independent P1 fixture checks for the proposed global query contracts."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
LABELS = {
    "Alcntara": "Alc\u00e2ntara", "Belm": "Bel\u00e9m", "Misericrdia": "Miseric\u00f3rdia",
    "Parque das Naes": "Parque das Na\u00e7\u00f5es", "Penha de Frana": "Penha de Fran\u00e7a",
    "Santo Antnio": "Santo Ant\u00f3nio", "So Vicente": "S\u00e3o Vicente",
    "So Domingos de Benfica": "S\u00e3o Domingos de Benfica",
}


def neighbourhood(location):
    if location["municipality"] not in ("Lisboa", "Lisbon"):
        return None
    label = location["neighbourhood"]
    return ("Lisboa", LABELS.get(label, label))


def nearest(candidates, radius):
    return min(((distance, code) for code, distance in candidates
                if distance is not None and distance < radius), default=None)


def main():
    assert nearest([("A", 400), ("B", None)], 400) is None
    assert nearest([("B", 300), ("A", 300)], 400) == (300, "A")
    assert nearest([], 400) is None
    assert nearest([("A", 399.99)], 400) == (399.99, "A")
    listings = json.loads((ROOT/"z_Code/data/original/79189_2.json").read_text(encoding="utf8"))
    labels = Counter(neighbourhood(p["location"]) for p in listings)
    assert labels.pop(None) == 7867 and sum(labels.values()) == 17153
    assert len(labels) == 24 and all(("Lisboa", v) in labels for v in LABELS.values())
    data = ROOT / "Dev/data"
    sites = {p.get("id"):p for p in ET.parse(data/"cultural_catalogue.xml").findall("place")}
    parishes = {p.findtext("location/parish") for p in sites.values()} - {None, ""}
    assert len(parishes) == 17
    assert all(not p.findtext("location/parish") for p in sites.values() if p.get("category") == "museum")
    records = json.loads((data/"synthetic_activity.json").read_text(encoding="utf8"))
    bookings = {(r[0],r[1],r[2]) for r in records["reservations"] if r[-1]=="fulfilled"}
    by_month = defaultdict(set)
    events = defaultdict(list)
    # The fixture records Lisbon local times with their UTC offsets.
    for event, person, restaurant, place, booking, when, _ in records["visits"]:
        if place:
            assert place in sites
        kind = "culture" if place else "dining"
        by_month[person, when[:7]].add(kind)
        if "2026-09" <= when[:7] < "2026-11" and (place or (booking, person, restaurant) in bookings):
            events[person].append((event,kind))
    q8 = sorted({p for (p, month), kinds in by_month.items() if len(kinds)==2})
    q12 = {p:len(rows) for p,rows in events.items() if len({k for _,k in rows})==2}
    assert sorted(q12)==[1,2,7,8,11,12] and sum(q12.values())==15
    assert 3 in q8
    print("Q08 before radius join:", q8, "Q12 event counts:", dict(sorted(q12.items())))
    print("Lisbon neighbourhood labels:",len(labels),"B2 recorded parishes:",len(parishes))


if __name__ == "__main__":
    main()
