"""Read-only wrappers. Local keys remain strings even when they contain digits."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import requests
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
sys.path.insert(0, str(ROOT.parent / "z_Code/scripts"))
from stays import quote

LABELS = json.loads((MODELS / "labels.json").read_text(encoding="utf-8"))
AS_OF = "2026-11-13T23:59:59.999999+00:00"


def local(command):
    result = subprocess.run(command, capture_output=True, timeout=60, check=True)
    return result.stdout.decode("utf-8")


def postgres(view):
    query = (MODELS / (view + ".sql")).read_text(encoding="utf-8")
    psql = Path(os.environ.get("PG_BIN", "")) / "psql"
    cmd = [
        str(psql),
        "-X",
        "-qAtw",
        "-h",
        "127.0.0.1",
        "-p",
        os.getenv("P2_PORT", "55481"),
        "-U",
        "dmi_p2",
        "-d",
        "postgres",
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        query,
    ]
    data = subprocess.run(
        cmd,
        env=dict(os.environ, PGCLIENTENCODING="UTF8", PGCONNECT_TIMEOUT="4"),
        capture_output=True,
        check=True,
        timeout=60,
    )
    return [json.loads(row) for row in data.stdout.splitlines()]


def phone(raw):
    for part in re.split("[/;]", raw or ""):
        number = re.sub(r"\s", "", part)
        match = re.fullmatch(r"(?:\+351|00351)?([29][0-9]{8})", number)
        if match:
            return "+351" + match[1]


def sites():
    db = Path(os.getenv("P2_BASEX", ROOT / ".runtime/basex"))
    if not (db / "data/lisbon").is_dir():
        raise FileNotFoundError("BaseX catalogue missing")
    xml = local(
        [
            "java",
            f"-Dorg.basex.path={db}",
            "-cp",
            str(ROOT.parent / "Dev/tools/BaseX124.jar"),
            "org.basex.BaseX",
            str(MODELS / "sites.xq"),
        ]
    )
    for row in ET.fromstring(xml):
        raw = row.findtext("telephone") or None
        yield (
            row.attrib["id"],
            row.findtext("name").strip(),
            row.attrib["category"],
            row.findtext("parish") or None,
            raw,
            phone(raw),
            float(row.findtext("latitude")) if row.findtext("latitude") else None,
            float(row.findtext("longitude")) if row.findtext("longitude") else None,
        )


def mongo():
    return MongoClient(
        os.getenv("MONGO_URI", "mongodb://127.0.0.1:27017"),
        serverSelectionTimeoutMS=4000,
        socketTimeoutMS=60000,
    )


def database(client):
    return client[os.getenv("MONGO_DATABASE", "dmi_79189_v2")]


def listings(selected=None):
    with mongo() as client:
        db = database(client)
        if not {"calendars", "accommodation"} <= set(db.list_collection_names()):
            raise ValueError("Missing A2 collections")
        match = {"location.municipality": {"$in": ["Lisboa", "Lisbon"]}}
        if selected:
            match["_id"] = selected
        pipeline = [
            {"$match": match},
            {"$project": {"location": 1, "capacity": 1, "amenities": 1, "name": 1}},
            {
                "$lookup": {
                    "from": "calendars",
                    "localField": "_id",
                    "foreignField": "_id",
                    "as": "calendar",
                }
            },
        ]
        for doc in db.accommodation.aggregate(pipeline):
            loc = doc["location"]
            area = loc.get("neighbourhood")
            wifi = any(
                a.lower() in ("wifi", "wi-fi", "wireless internet")
                for a in doc.get("amenities") or []
            )
            cents = None
            if doc["calendar"]:
                ledger = doc["calendar"][0]
                if ledger["currency"] != "EUR" or ledger["capacity"] != doc.get("capacity"):
                    raise ValueError("Inconsistent calendar")
                try:
                    cents = quote(ledger, "2027-01-15", "2027-01-16", 1, AS_OF)["total"]
                except ValueError as exc:
                    if str(exc) not in {"Capacity", "Unavailable night", "Stay length"}:
                        raise
            yield (
                doc["_id"],
                doc.get("name"),
                LABELS.get(area, area),
                doc.get("capacity"),
                wifi,
                loc.get("latitude"),
                loc.get("longitude"),
                cents,
            )


def elastic(method, path, body=None):
    url = os.getenv("ES_URL", "http://127.0.0.1:9200").rstrip("/")
    response = requests.request(method, url + "/" + path, json=body, timeout=(4, 120))
    response.raise_for_status()
    data = response.json()
    if data.get("timed_out") or data.get("_shards", {}).get("failed"):
        raise RuntimeError("Incomplete Elasticsearch response")
    return data


def index():
    return os.getenv("ES_REVIEW_INDEX", "dmi-79189-v2-reviews")


def feedback():
    body = json.loads((MODELS / "feedback.json").read_text())
    pit = elastic("POST", index() + "/_pit?keep_alive=3m")["id"]
    try:
        while True:
            body["pit"] = {"id": pit, "keep_alive": "3m"}
            page = elastic("POST", "_search", body)
            pit = page.get("pit_id", pit)
            group = page["aggregations"]["listings"]
            for b in group["buckets"]:
                hits = b["quiet"]["latest"]["hits"]["hits"]
                snippet = None
                if hits:
                    snippet = hits[0].get("highlight", {}).get("comments", [None])[0]
                yield (
                    b["key"]["lid"],
                    b["doc_count"],
                    b["scores"]["count"],
                    b["scores"]["avg"],
                    b["texts"]["doc_count"],
                    b["food"]["doc_count"],
                    b["calm"]["doc_count"],
                    b["quiet"]["doc_count"],
                    snippet,
                )
            if not group.get("after_key") or not group["buckets"]:
                break
            body["aggs"]["listings"]["composite"]["after"] = group["after_key"]
    finally:
        elastic("DELETE", "_pit", {"id": pit})
