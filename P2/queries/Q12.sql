WITH events AS (
 SELECT v.*,coalesce(venue,place) AS destination,raw_phone,phone
 FROM visit v LEFT JOIN restaurant USING(rid) LEFT JOIN site USING(sid)
 WHERE month IN ('2026-09','2026-10') AND (fulfilled=1 OR place IS NOT NULL)
), eligible AS (
 SELECT pid FROM events GROUP BY pid HAVING count(rid)>0 AND count(sid)>0
), candidates AS (
 SELECT sid,lid,title,eur,metres,recent,scored,mean_score,
 row_number() OVER (PARTITION BY sid ORDER BY metres,lid) AS rank
 FROM heritage JOIN budget USING(lid) JOIN feedback USING(lid) WHERE recent>0
)
SELECT pid,representative,vid,instant,lisbon_time,CASE WHEN rid IS NULL THEN 'culture' ELSE 'dining' END AS kind,
 rid,sid,destination,raw_phone,phone,lid,title,eur,round(metres,1) AS distance_m,recent,scored,mean_score
FROM events JOIN eligible USING(pid) LEFT JOIN candidates USING(sid)
WHERE rank=1 OR rank IS NULL ORDER BY pid,instant,vid;
