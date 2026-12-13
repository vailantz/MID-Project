-- These relations live only for one request (or one batch).
CREATE TABLE listing(lid TEXT PRIMARY KEY, title TEXT, area TEXT, capacity INTEGER,
 wifi INTEGER, lat REAL, lon REAL, cents INTEGER);
CREATE TABLE restaurant(rid TEXT PRIMARY KEY, venue TEXT, rating REAL, portuguese INTEGER,
 lat REAL, lon REAL);
CREATE TABLE site(sid TEXT PRIMARY KEY, place TEXT, category TEXT, parish TEXT,
 raw_phone TEXT, phone TEXT, lat REAL, lon REAL);
CREATE TABLE visit(vid TEXT PRIMARY KEY, pid TEXT, representative TEXT,
 instant TEXT, lisbon_time TEXT, month TEXT, party INTEGER, rid TEXT, sid TEXT, fulfilled INTEGER,
 CHECK ((rid IS NULL) <> (sid IS NULL)));
CREATE TABLE feedback(lid TEXT PRIMARY KEY, recent INTEGER, scored INTEGER,
 mean_score REAL, texts INTEGER, food INTEGER, calm INTEGER, quiet INTEGER, snippet TEXT);
CREATE TABLE dining(lid TEXT, rid TEXT, metres REAL, PRIMARY KEY(lid,rid)) WITHOUT ROWID;
CREATE TABLE culture(lid TEXT, sid TEXT, metres REAL, PRIMARY KEY(lid,sid)) WITHOUT ROWID;

CREATE VIEW offers AS SELECT *, cents/100.0 AS eur FROM listing WHERE cents IS NOT NULL;
CREATE VIEW budget AS SELECT * FROM offers WHERE cents<=15000;
CREATE VIEW nearby AS SELECT * FROM dining JOIN restaurant USING(rid) WHERE metres<400;
CREATE VIEW heritage AS SELECT * FROM culture JOIN site USING(sid) WHERE metres<400;
CREATE VIEW mixed_month AS
 SELECT pid,month FROM visit GROUP BY pid,month HAVING count(rid)>0 AND count(sid)>0;
