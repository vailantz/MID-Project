"""One transient GAV workspace per execution. No result or source cache."""

from contextlib import closing
from math import sqrt
import sqlite3

import sources
from geometry import pairs

QUERIES = tuple(f"Q{i:02}" for i in range(1, 13))
DINING = {1, 3, 5, 6, 7, 9, 10, 11}
CULTURE = {2, 4, 8, 9, 10, 11, 12}
VISITS = {7, 8, 12}


class Correlation:
    def __init__(self):
        self.n = self.x = self.y = self.xx = self.yy = self.xy = 0

    def step(self, x, y):
        self.n += 1
        dx, dy = x - self.x, y - self.y
        self.x += dx / self.n
        self.y += dy / self.n
        self.xx += dx * (x - self.x)
        self.yy += dy * (y - self.y)
        self.xy += dx * (y - self.y)

    def finalize(self):
        if self.xx > 0 and self.yy > 0:
            return self.xy / sqrt(self.xx * self.yy)


class SourceError(RuntimeError):
    pass


def read(db, source, table, rows):
    columns = len(db.execute(f"SELECT * FROM {table} LIMIT 0").description)
    marks = ",".join(["?"] * columns)
    try:
        db.executemany(f"INSERT INTO {table} VALUES ({marks})", rows())
    except Exception as exc:
        raise SourceError(
            f"{source} failed while reading {table} ({type(exc).__name__})"
        ) from exc


def plan(ids):
    numbers = {int(q[1:]) for q in ids}
    return numbers & DINING, numbers & CULTURE, numbers & VISITS, max(numbers) >= 9


def prepare(db, ids, listing):
    dining, culture, visits, reviews = plan(ids)
    db.create_aggregate("pearson", 2, Correlation)
    db.execute("PRAGMA temp_store=MEMORY")
    db.executescript((sources.MODELS / "global.sql").read_text())
    selected = listing if set(ids) <= {"Q01", "Q02"} else None
    read(db, "A2", "listing", lambda: sources.listings(selected))
    if dining or "Q12" in ids:
        read(db, "B1", "restaurant", lambda: sources.postgres("dining"))
    if visits:
        read(db, "B1", "visit", lambda: sources.postgres("visits"))
    if culture:
        read(db, "B2", "site", sources.sites)
    if reviews:
        read(db, "A1", "feedback", sources.feedback)
    if visits and culture:
        missing = db.execute(
            "SELECT count(*) FROM visit v LEFT JOIN site s USING(sid) WHERE v.sid IS NOT NULL AND s.sid IS NULL"
        ).fetchone()[0]
        if missing:
            raise SourceError(f"B1 references {missing} missing B2 destinations")
    for wanted, table, relation, radius in [
        (dining, "restaurant", "dining", 400),
        (culture, "site", "culture", 500),
    ]:
        if wanted:
            homes = db.execute("SELECT lid,lat,lon FROM listing")
            key = "rid" if table == "restaurant" else "sid"
            points = db.execute(f"SELECT {key},lat,lon FROM {table}")
            db.executemany(f"INSERT INTO {relation} VALUES (?,?,?)", pairs(homes, points, radius))


def query(db, key, listing):
    if key not in QUERIES:
        raise ValueError("Unknown global query")
    sql = (sources.ROOT / "queries" / (key + ".sql")).read_text(encoding="utf-8")
    return db.execute(sql, {"listing": listing})


def execute(ids, listing, limit):
    if not ids or not set(ids) <= set(QUERIES) or not listing or limit < 0:
        raise ValueError("Invalid request")
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        prepare(db, ids, listing)
        output = {}
        for key in ids:
            rows = []
            count = 0
            for row in query(db, key, listing):
                count += 1
                if not limit or count <= limit:
                    rows.append(dict(row))
            output[key] = dict(count=count, rows=rows)
        return output
