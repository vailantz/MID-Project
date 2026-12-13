"""Executable examples for Appendix E of P1, with stipulated distances."""

import sqlite3
import unittest

from mediator import Correlation, query
from sources import MODELS, phone


class Contracts(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.create_aggregate("pearson", 2, Correlation)
        self.db.executescript((MODELS / "global.sql").read_text())
        self.db.executescript("""
        INSERT INTO listing VALUES
         ('A','Alfama Flat','F1',4,1,NULL,NULL,10000),
         ('B','B','F1',2,1,NULL,NULL,18000);
        INSERT INTO restaurant VALUES ('1','Casa',4,1,NULL,NULL),('2','Patio',4.8,1,NULL,NULL);
        INSERT INTO site VALUES
         ('1','Aurora','monument','Santa Maria Maior',NULL,NULL,NULL,NULL),
         ('2','Museum','museum',NULL,NULL,NULL,NULL,NULL);
        """)

    def rows(self, n):
        return query(self.db, f"Q{n:02}", "A").fetchall()

    def test_pairs_and_filters(self):
        self.db.executescript("""
        INSERT INTO dining VALUES ('A','1',300),('A','2',450),('B','1',250);
        INSERT INTO culture VALUES ('A','1',300),('A','2',450),('B','1',300);
        """)
        self.assertEqual(self.rows(1), [("A", "Alfama Flat", "1", "Casa", 4, 300)])
        self.assertEqual(
            self.rows(2), [("A", "Alfama Flat", "1", "Aurora", "monument", 300, None, None)]
        )
        self.assertEqual(
            self.rows(4), [("A", "Alfama Flat", "1", "Aurora", 100, 300, None, None)]
        )
        self.db.executescript(
            "UPDATE listing SET cents=9000 WHERE lid='B';UPDATE dining SET metres=250 WHERE rid='1';"
        )
        self.assertEqual(self.rows(3), [("A", "Alfama Flat", "1", "Casa", 4, 100, 4, 250)])

    def test_groups(self):
        self.db.executescript("""
        INSERT INTO dining VALUES ('A','1',200),('A','2',300),('B','1',200),('B','2',300);
        """)
        self.assertEqual(self.rows(5), [("A", "Alfama Flat", 100, 2, 2, 4.4, 200)])
        self.db.executescript("""
        UPDATE listing SET cents=12000 WHERE lid='B';
        INSERT INTO listing VALUES ('C','C','F2',2,0,NULL,NULL,9000);
        DELETE FROM dining WHERE rid='2';
        """)
        self.assertEqual(self.rows(6), [("F1", 2, 110, 1), ("F2", 1, 90, 0)])
        self.db.execute("UPDATE listing SET area=NULL WHERE lid='A'")
        self.assertEqual(self.rows(6)[-1], (None, 1, 100, 1))

    def test_visits(self):
        self.db.executescript("""
        INSERT INTO dining VALUES ('A','1',200),('B','1',200),('A','2',300);
        INSERT INTO culture VALUES ('A','1',300),('B','1',400);
        INSERT INTO visit VALUES
        ('1','501','Ana','1','1','2026-09',2,'1',NULL,1),
        ('2','502','Ana','2','2','2026-09',3,'1',NULL,0),
        ('3','501','Ana','3','3','2026-09',2,NULL,'1',0),
        ('4','501','Ana','4','4','2026-09',2,NULL,'1',0);
        """)
        self.assertEqual(self.rows(7), [("1", "Casa", 2, 5, 2), ("2", "Patio", 0, 0, 1)])
        self.assertEqual(
            self.rows(8), [("501", "Ana", "2026-09", "1", "Aurora", "A", "Alfama Flat", 300)]
        )
        self.db.execute("UPDATE visit SET month='2026-10' WHERE sid IS NOT NULL")
        self.assertEqual(self.rows(8), [])

    def test_correlation(self):
        self.db.executescript("""
        INSERT INTO feedback VALUES ('A',1,0,NULL,1,0,1,1,'quiet'),('B',3,0,NULL,3,3,0,0,NULL);
        INSERT INTO culture VALUES ('A','1',300),('B','1',300),('B','2',410),('B','3',450);
        INSERT INTO dining VALUES ('A','1',100),('B','2',100);
        UPDATE restaurant SET rating=2*rid;
        """)
        self.assertEqual(self.rows(9), [(2, 2, 1)])
        self.db.execute("UPDATE restaurant SET rating=4")
        self.assertEqual(self.rows(9), [(2, 2, None)])

    def test_selection(self):
        self.db.executescript("""
        UPDATE listing SET capacity=4,cents=14000;
        UPDATE site SET phone='+351213250800',raw_phone='213250800' WHERE sid='1';
        INSERT INTO feedback SELECT lid,2,2,4,2,0,2,2,'quiet' FROM listing;
        INSERT INTO dining VALUES ('A','1',250),('A','2',300),('B','1',250),('B','2',300);
        INSERT INTO culture VALUES ('A','1',200),('B','2',100);
        UPDATE restaurant SET rating=4.1+0.2*rid;
        """)
        (row,) = self.rows(10)
        self.assertEqual(
            row[:10],
            ("A", "Alfama Flat", 140, 2, "1", "Aurora", 200, "213250800", "+351213250800", 2),
        )
        self.assertAlmostEqual(row[-1], 4.4)
        self.db.executescript("""
        UPDATE site SET raw_phone='4021',phone=NULL;
        UPDATE listing SET cents=11000;
        UPDATE feedback SET quiet=1,snippet='not quiet';
        DELETE FROM culture WHERE lid='B';
        UPDATE culture SET metres=300;
        INSERT INTO culture VALUES ('A','2',300);
        UPDATE restaurant SET rating=4.2 WHERE rid='1';
        UPDATE restaurant SET rating=4.6 WHERE rid='2';
        """)
        (row,) = self.rows(11)
        self.assertEqual(
            row[:-1],
            ("A", "Alfama Flat", 110, 1, "not quiet", "1", "Aurora", 300, "4021", None, 2),
        )
        self.assertAlmostEqual(row[-1], 4.4)

    def test_timeline(self):
        self.db.executescript("""
        INSERT INTO visit VALUES ('1','501','Ana','1','12:05','2026-09',2,'1',NULL,1),
         ('2','501','Ana','2','14:00','2026-09',2,NULL,'1',0),
         ('3','503','Ana','1','12:05','2026-09',2,'1',NULL,1);
        INSERT INTO feedback VALUES ('A',3,2,4.5,3,0,0,0,NULL),('B',1,0,NULL,1,0,0,0,NULL);
        INSERT INTO culture VALUES ('A','1',250),('B','1',100);
        UPDATE listing SET cents=11000 WHERE lid='A';
        """)
        raw = "+351 213 250 800 / 835"
        self.db.execute("UPDATE site SET raw_phone=?,phone=?", (raw, phone(raw)))
        first, last = self.rows(12)
        self.assertEqual(first[2], "1")
        self.assertEqual(
            last[9:], (raw, "+351213250800", "A", "Alfama Flat", 110, 250, 3, 2, 4.5)
        )
        self.db.execute("DELETE FROM feedback")
        self.assertIsNone(self.rows(12)[1][-1])
        self.db.execute("UPDATE visit SET fulfilled=0")
        self.assertEqual(self.rows(12), [])
