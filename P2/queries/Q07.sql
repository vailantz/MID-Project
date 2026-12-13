WITH activity AS (
 SELECT rid,count(*) AS visits,sum(party) AS attendances
 FROM visit WHERE month='2026-09' AND rid IS NOT NULL GROUP BY rid
), options AS (
 SELECT rid,count(*) AS listings FROM dining WHERE metres<400 GROUP BY rid
)
SELECT rid,venue,coalesce(visits,0) AS visits,coalesce(attendances,0) AS attendances,listings
FROM restaurant JOIN options USING(rid) LEFT JOIN activity USING(rid) ORDER BY rid;
