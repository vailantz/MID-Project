"""Small fixed cases for validation, temporal conflicts and duplicate observations."""

from copy import deepcopy
import unittest
import sqlite3
import json
from unittest.mock import patch
from collections import Counter
from ingest import local_profiles
from support import require_ready
from rules import date_value, normalize, phone_value, resolve
from quotes import documents, select_quote, eligible_properties
from test_databases import reference_price
from owners import (
    fiscal_values,
    cc_valid,
    calendar,
    generate,
    validate_document,
    validate_owners,
    document_status,
)


class LocalSources(unittest.TestCase):
    def test_same_account_keeps_independent_evidence(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE observations(kind, entity, payload)")
        for role, name, phone in [("host", None, "+351 912345678"),
                                  ("reviewer", "Laura", "+44 7261867400")]:
            raw = dict(name=name, phone=phone, observed_at=None, role=role)
            row = dict(record_id=role, raw=raw, values=raw, flags=[])
            db.execute("INSERT INTO observations VALUES(?, 'P1', ?)", (role, json.dumps(row)))
        _, host = next(local_profiles(db, "host"))
        _, reviewer = next(local_profiles(db, "reviewer"))
        self.assertIsNone(host["name"])
        self.assertEqual(host["phone"], "+351 912345678")
        self.assertEqual(reviewer["name"], "Laura")
        self.assertEqual(reviewer["phone"], "+44 7261867400")

    def test_local_readiness_uses_only_selected_engine(self):
        with patch("support.REPORTS") as reports, patch("support.mongo") as mongo, patch("support.es") as es:
            (reports / "preparation.json").exists.return_value = False
            es.return_value = {"index": {"mappings": {"_meta": {
                "schema_version": 4, "ingestion_complete": True}}}}
            require_ready("es")
            mongo.assert_not_called()
            es.reset_mock()
            client = mongo.return_value.__enter__.return_value
            client.__getitem__.return_value.state.find_one.return_value = {
                "ready": True, "quote_schema_version": 1, "owner_schema_version": 2}
            require_ready("mongo")
            es.assert_not_called()


class OwnerRules(unittest.TestCase):
    def fixture(self, count=40):
        hosts = {str(i): "P" + f"{i:024x}" for i in range(count)}
        activity = {
            str(i): {
                "published_count": int(i < count - 5),
                "last_published_on": (
                    "2026-09-01" if i < count - 5 else "2024-01-01"
                ),
            }
            for i in range(count)
        }
        return hosts, activity

    def test_fiscal_remainders_zero_and_one(self):
        for prefix in ("21000009", "21000004"):
            self.assertEqual(fiscal_values(prefix + "0", Counter()), (prefix + "0", None))
            self.assertEqual(fiscal_values(prefix + "1", Counter()), (None, "invalid_checksum"))

    def test_fiscal_quality(self):
        self.assertEqual(fiscal_values("123456789", Counter()), ("123456789", None))
        self.assertEqual(fiscal_values("123456788", Counter()), (None, "invalid_checksum"))
        self.assertEqual(fiscal_values("", Counter()), (None, "missing_nif"))
        self.assertEqual(fiscal_values("12345", Counter()), (None, "invalid_format"))
        hosts, activity = self.fixture(200)
        owners = generate(hosts, activity)
        disputed = [o["fiscal"] for o in owners if o["fiscal"]["issue"] == "duplicate_nif"]
        self.assertEqual(len(disputed), 2)
        self.assertEqual(disputed[0]["raw"], disputed[1]["raw"])
        self.assertTrue(all(d["nif"] is None for d in disputed))
        disputed[0]["nif"] = disputed[0]["raw"]
        with self.assertRaises(ValueError):
            validate_owners(owners, hosts)

    def test_owner_document_formats(self):
        self.assertTrue(cc_valid("000000000ZZ4"))
        self.assertFalse(cc_valid("000000000ZZ5"))
        hosts, activity = self.fixture()
        for owner in generate(hosts, activity):
            self.assertEqual(
                validate_document(owner["identity_document"]), owner["document_key"]
            )
        passport = {
            "issuing_country": "GB",
            "type": "PASSPORT",
            "number": "001234567",
            "nationality": "British",
            "expires_on": "2035-01-01",
            "is_synthetic": True,
        }
        self.assertTrue(validate_document(passport).endswith("001234567"))
        for number in [None, "12345", "12345678X"]:
            with self.assertRaises(ValueError):
                validate_document({**passport, "number": number})

    def test_owner_date_domain_and_inclusive_expiry(self):
        for value in ["1900-01-01", "2199-12-31"]:
            self.assertEqual(calendar(value).isoformat(), value)
        for value in ["1899-12-31", "2200-01-01", "2026-02-30"]:
            with self.assertRaises(ValueError):
                calendar(value)
        hosts, activity = self.fixture()
        owner = generate(hosts, activity)[0]
        owner["identity_document"]["expires_on"] = "2035-10-20"
        self.assertTrue(
            document_status(owner, "2035-10-20")["documentation_up_to_date"]
        )
        self.assertTrue(document_status(owner, "2035-10-21")["needs_renewal"])

    def test_owner_report_scenario_is_reproducible(self):
        hosts = {str(i): "P" + f"{i:024x}" for i in range(9484)}
        activity = {
            str(i): {
                "published_count": int(i < 7820),
                "last_published_on": "2026-01-01" if i < 7820 else None,
            }
            for i in range(9484)
        }
        records = generate(hosts, activity)
        self.assertEqual(records, generate(hosts, activity))
        self.assertEqual(
            sum(o["identity_document"]["type"] == "CC" for o in records), 6693
        )
        self.assertEqual(sum(o["active"] and o["needs_renewal"] for o in records), 30)
        self.assertEqual(
            sum(not o["active"] and o["needs_renewal"] for o in records), 357
        )

    def test_owner_critical_documents_are_prevalidated(self):
        hosts, activity = self.fixture()
        records = generate(hosts, activity)
        for change in [
            lambda r: r[0].pop("identity_document"),
            lambda r: r[0]["identity_document"].update(number="bad"),
            lambda r: r[1].update(
                identity_document=deepcopy(r[0]["identity_document"]),
                document_key=r[0]["document_key"],
            ),
            lambda r: r.append(deepcopy(r[0])),
        ]:
            bad = deepcopy(records)
            change(bad)
            with self.assertRaises((ValueError, KeyError)):
                validate_owners(bad, hosts)

    def test_owner_activity_combines_multiple_properties(self):
        person = "P" + "1" * 24
        hosts = {"10": person, "20": person}
        activity = {
            "10": {"published_count": 3, "last_published_on": "2026-01-01"},
            "20": {"published_count": 2, "last_published_on": "2026-10-01"},
        }
        owner = generate(hosts, activity)[0]
        self.assertEqual(owner["activity"]["accommodation_count"], 2)
        self.assertEqual(owner["activity"]["published_count"], 5)
        self.assertEqual(owner["activity"]["last_published_on"], "2026-10-01")
        self.assertTrue(owner["active"])

    def test_owner_queries_keep_activity_snapshot_and_original(self):
        hosts, activity = self.fixture()
        owner = generate(hosts, activity)[0]
        before = deepcopy(owner)
        result = document_status(owner, "2199-01-01")
        self.assertEqual(owner, before)
        self.assertEqual(result["activity"], owner["activity"])
        self.assertEqual(result["reference_dates"]["activity_as_of"], "2026-11-13")
        self.assertEqual(result["reference_dates"]["status_as_of"], "2199-01-01")

    def test_owner_inconsistent_states_are_rejected(self):
        hosts, activity = self.fixture()
        records = generate(hosts, activity)
        for field in ["active", "documentation_up_to_date", "needs_renewal"]:
            bad = deepcopy(records)
            bad[0][field] = not bad[0][field]
            with self.assertRaises(ValueError):
                validate_owners(bad, hosts)
        bad = deepcopy(records)
        bad[0]["active"] = False
        bad[0]["activity"]["published_count"] = 0
        with self.assertRaises(ValueError):
            validate_owners(bad, hosts)


class QuoteRules(unittest.TestCase):
    def raw(self, amount="100", time="2026-10-01T12:00:00Z"):
        return {
            "quote_id": "Q1-demo",
            "listing_id": "1",
            "origin": "simulated",
            "amount": amount,
            "currency": "EUR",
            "price_basis": "per_night",
            "fees_included": None,
            "checkin": "2026-11-01",
            "checkout": "2026-11-04",
            "observed_at": time,
        }

    def document(self, *rows):
        return documents([{"raw": {"price_quotes": list(rows)}}], "1")[0]

    def test_reference_calculation_for_temporal_boundaries(self):
        later = self.raw("120", "2026-10-02T12:00:00Z")
        undated = self.raw("120", None)
        for observations, amount in [
            ([self.raw(), later], 120),
            ([later, self.raw()], 120),
            ([later, undated], 120),
            ([later, self.raw(), undated], None),
            ([self.raw(), self.raw("120")], None),
            ([self.raw("-10")], None),
        ]:
            price = reference_price(self.document(*observations))
            self.assertEqual(price and price["amount"].to_decimal(), amount)

    def test_property_pages_break_price_ties_by_listing_id(self):
        from bson import Decimal128
        rows = [{"property":{"listing_id":key}, "quote":{"price":{"amount":Decimal128(price)}}}
                for key, price in [("3","100"), ("1","100"), ("2","90")]]
        with patch("quotes.matching_properties", return_value=rows):
            self.assertEqual(eligible_properties(None, offset=1, size=1), [rows[1]])
            self.assertEqual(eligible_properties(None, offset=3, size=1), [])

    def test_price_policy_is_applied_without_changing_history(self):
        document = self.document(self.raw("120", "2026-10-02T12:00:00Z"), self.raw())
        before = deepcopy(document)
        selected = select_quote(document)
        self.assertEqual(selected["price"]["amount"].to_decimal(), 120)
        self.assertEqual(
            select_quote(document, "agreement-only")["status"], "unresolved"
        )
        self.assertEqual(document, before)
        self.assertNotIn("price", document)

    def test_price_unknown_date_and_tie_remain_unresolved(self):
        for time in (None, "2026-10-01T12:00:00Z"):
            d = self.document(self.raw(), self.raw("120", time))
            self.assertEqual(select_quote(d)["status"], "unresolved")

    def test_price_invalid_values_are_retained(self):
        bad = self.raw("-10", "1019-10-01T12:00:00Z")
        d = self.document(bad, self.raw())
        self.assertEqual(d["observations"][0]["raw"], bad)
        self.assertIsNone(d["observations"][0]["values"]["amount"])
        self.assertEqual(select_quote(d)["price"]["amount"].to_decimal(), 100)

    def test_price_exact_copies_are_both_retained(self):
        d = self.document(self.raw("100.00"), self.raw("100.00"))
        self.assertEqual(len(d["observations"]), 2)
        self.assertEqual(select_quote(d)["price"]["amount"].to_decimal(), 100)

    def test_price_currency_and_period_are_validated(self):
        bad = self.raw()
        bad.update(currency="EURO", checkin="2026-11-05")
        o = self.document(bad)["observations"][0]
        self.assertIn("invalid_currency", o["quality_flags"])
        self.assertIn("invalid_period", o["quality_flags"])
        self.assertEqual(select_quote(self.document(bad))["status"], "unavailable")

    def test_price_basis_is_not_inferred(self):
        raw = self.raw()
        raw["price_basis"] = "unspecified"
        self.assertEqual(
            select_quote(self.document(raw))["price"]["price_basis"], "unspecified"
        )


class QualityRules(unittest.TestCase):
    def test_national_phone_is_flagged_only_when_its_digits_need_normalising(self):
        raw = {"person_id": "P" + "1" * 24, "phone": "915478281",
               "country": "Portugal", "observed_at": "2026-10-01T12:00:00Z"}
        values, flags = normalize(raw, "person")
        self.assertEqual(values["phone"], "+351 915478281")
        self.assertNotIn("normalized_phone", flags)
        _, flags = normalize({**raw, "phone": "915 478 281"}, "person")
        self.assertIn("normalized_phone", flags)

    def test_boolean_review_scores_are_invalid(self):
        raw = {"person_id": "P" + "1" * 24, "review_id": "R1-2",
               "record_id": "R1-2:snapshot", "listing_id": "1",
               "date": "2026-01-01", "observed_at": "2026-10-01T12:00:00Z",
               "comments": "Good"}
        for score in (True, False):
            values, flags = normalize({**raw, "review_score": score}, "review")
            self.assertIsNone(values["review_score"])
            self.assertIn("invalid_review_score", flags)

    def test_person_history_retains_distinct_source_references(self):
        first = self.observation("property-1", 4, "2026-10-01T12:00:00Z")
        second = {**deepcopy(first), "record_id": "property-2"}
        result = resolve([first, second, deepcopy(first)], ["score"])
        self.assertEqual([(o["record_id"], o["occurrences"]) for o in result["observations"]],
                         [("property-1", 2), ("property-2", 1)])

    def test_ratings_preserve_usable_components(self):
        old = self.observation("old", 0, "2026-10-01T12:00:00Z")
        new = self.observation("new", 0, "2026-10-02T12:00:00Z")
        old["values"]["ratings"] = {"rating": 4.8, "cleanliness": 4.7}
        new["values"]["ratings"] = {"rating": None, "cleanliness": 4.9}
        result = resolve([old, new], ["ratings"])
        self.assertEqual(result["ratings"], {"rating": 4.8, "cleanliness": 4.9})
        self.assertEqual(result["resolution"]["ratings"]["fields"]["cleanliness"]["record_id"], "new")

    def test_ratings_conflict_does_not_erase_agreeing_components(self):
        old = self.observation("old", 0, None)
        new = self.observation("new", 0, "2026-10-02T12:00:00Z")
        old["values"]["ratings"] = {"rating": 4.8, "cleanliness": 4.7}
        new["values"]["ratings"] = {"rating": 4.0, "cleanliness": 4.7}
        result = resolve([old, new], ["ratings"])
        self.assertEqual(result["ratings"], {"rating": None, "cleanliness": 4.7})
        self.assertIn("unresolved_ratings", result["quality_flags"])

    def test_missing_amenities_do_not_replace_known_amenities(self):
        old = self.observation("old", 0, "2026-10-01T12:00:00Z")
        new = self.observation("new", 0, "2026-10-02T12:00:00Z")
        old["values"]["amenities"] = ["Wifi"]
        new["values"]["amenities"] = None
        self.assertEqual(resolve([old, new], ["amenities"])["amenities"], ["Wifi"])
        new["values"]["amenities"] = []
        self.assertEqual(resolve([old, new], ["amenities"])["amenities"], [])

    def test_normalisation_keeps_missing_amenities_unknown_for_resolution(self):
        raw = {"host_person_id": "P" + "1" * 24, "record_id": "1:snapshot",
               "listing_id": "1", "observed_at": "2026-10-01T12:00:00Z",
               "location": {"municipality": "Lisboa", "neighbourhood": None,
                            "latitude": 38.7, "longitude": -9.1},
               "ratings": {"rating": 4.8}, "amenities": None, "price_quotes": [],
               "review_summary": {"first_date": None, "last_date": None},
               "last_scraped": "2026-09-19"}
        values, flags = normalize(raw, "property")
        self.assertIsNone(values["amenities"])
        self.assertIn("missing_amenities", flags)

    def test_missing_identity_is_rejected(self):
        with self.assertRaises(ValueError):
            normalize({"person_id": "", "review_id": "R1", "record_id": "r1"}, "review")
        with self.assertRaisesRegex(ValueError, "property reference"):
            normalize(
                {
                    "person_id": "P" + "1" * 24,
                    "review_id": "R10-123",
                    "record_id": "r1",
                    "listing_id": "20",
                },
                "review",
            )

    def observation(self, record, value, time):
        return {
            "record_id": record,
            "raw": {"value": value, "time": time},
            "values": {"score": value, "observed_at": time},
            "flags": [],
        }

    def test_dates_preserve_unknowns(self):
        self.assertEqual(date_value("02/01/2019"), "2019-01-02")
        for value in [None, "", "1019-01-01", "2019-02-30", "tomorrow", "9999-01-01"]:
            self.assertIsNone(date_value(value))

    def test_phone_formats_and_invalid_values(self):
        self.assertEqual(phone_value("00351912345678"), "+351 912345678")
        self.assertEqual(phone_value("912 345 678", "Portugal"), "+351 912345678")
        for value in ["+351 12345", "+999 912345678", "912345678", None]:
            self.assertIsNone(phone_value(value))
        self.assertIsNone(phone_value("912345678", "Unknown"))

    def test_newer_score(self):
        old = self.observation("old", 2, "2026-10-01T12:00:00Z")
        new = self.observation("new", 5, "2026-10-02T12:00:00Z")
        result = resolve([new, old], ["score"])
        self.assertEqual(result["score"], 5)
        self.assertEqual(result["resolution"]["score"]["record_id"], "new")

    def test_missing_time_does_not_win(self):
        old = self.observation("old", 2, "2026-10-01T12:00:00Z")
        unknown = self.observation("unknown", 5, None)
        result = resolve([old, unknown], ["score"])
        self.assertIsNone(result["score"])
        self.assertIn("unresolved_score", result["quality_flags"])

    def test_same_time_conflict(self):
        result = resolve(
            [
                self.observation("a", 2, "2026-10-01T12:00:00Z"),
                self.observation("b", 5, "2026-10-01T12:00:00Z"),
            ],
            ["score"],
        )
        self.assertIsNone(result["score"])

    def test_exact_duplicate_is_one_observation(self):
        original = self.observation("same", 4, "2026-10-01T12:00:00Z")
        result = resolve([original, deepcopy(original)], ["score"])
        self.assertEqual(result["score"], 4)
        self.assertEqual(len(result["observations"]), 1)
        self.assertEqual(result["observations"][0]["occurrences"], 2)

    def test_coordinate_pair_is_atomic(self):
        observations = []
        for key, pair, time in [
            ("a", [-9.1, 38.7], "2026-10-01T12:00:00Z"),
            ("b", [-9.2, 38.8], "2026-10-02T12:00:00Z"),
        ]:
            observations.append(
                {
                    "record_id": key,
                    "raw": {"position": pair},
                    "values": {"position": pair, "observed_at": time},
                    "flags": [],
                }
            )
        self.assertEqual(resolve(observations, ["position"])["position"], [-9.2, 38.8])
        observations[1]["values"]["observed_at"] = None
        self.assertIsNone(resolve(observations, ["position"])["position"])

    def test_truncated_comment(self):
        observations = []
        for key, text, time in [
            ("a", "Quiet and", "2026-10-01T12:00:00Z"),
            ("b", "Quiet and comfortable apartment.", "2026-10-02T12:00:00Z"),
        ]:
            observations.append(
                {
                    "record_id": key,
                    "raw": {"comments": text},
                    "values": {"comments": text, "observed_at": time},
                    "flags": [],
                }
            )
        result = resolve(observations, ["comments"])
        self.assertEqual(result["comments"], "Quiet and comfortable apartment.")
        self.assertIn("truncated_text_candidate", result["quality_flags"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
