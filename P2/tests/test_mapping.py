import unittest
from unittest.mock import patch

from geometry import distance, pairs
from mediator import execute, SourceError
from sources import phone
from verification import assess
from identity import guest_document


class Rules(unittest.TestCase):
    def test_grid_matches_exhaustive(self):
        points = [(i, 38.69 + i * 0.0007, -9.16 + i * 0.00051) for i in range(50)]
        expected = {
            (i, j) for i, a, b in points for j, c, d in points if distance(a, b, c, d) < 500
        }
        found = {
            (i, j) for i, j, _ in pairs(points, points + [(99, None, None), (98, 120, 0)], 500)
        }
        self.assertEqual(found, expected)
        self.assertEqual(list(pairs(points, points, 0)), [])

    def test_phones(self):
        for raw in ["00351 213250800", "-; +351 213 250 800 / 835", "213250800"]:
            self.assertEqual(phone(raw), "+351213250800")
        for raw in [None, "4021", "21325080x", "812345678"]:
            self.assertIsNone(phone(raw))

    def test_id_history(self):
        review = dict(status="published", date="2026-05-04")
        booking = dict(status="completed", end="2026-05-04")
        author = dict(
            identity_document=guest_document(1), previous_documents=[], phone="+351 910000001"
        )
        guest = dict(
            identity_document=guest_document(2),
            previous_documents=[],
            phone_number="910000001",
            phone_country="Portugal",
        )
        self.assertFalse(assess(review, booking, author, guest)["verified"])
        guest["previous_documents"].append(guest_document(1))
        self.assertTrue(assess(review, booking, author, guest)["verified"])
        for bad in [dict(review, status="hidden"), dict(review, date="2026-05-03")]:
            self.assertFalse(assess(bad, booking, author, guest)["verified"])
        booking["status"] = "cancelled"
        self.assertFalse(assess(review, booking, author, guest)["verified"])

    def test_bad_request(self):
        with self.assertRaises(ValueError):
            execute(["Q99"], "6499", 1)

    def test_partial_read(self):
        def broken(selected):
            yield ("6499", "Title", None, 2, 1, 38, -9, 10000)
            raise TimeoutError

        with patch("sources.listings", broken), self.assertRaisesRegex(SourceError, "A2"):
            execute(["Q01"], "6499", 1)
