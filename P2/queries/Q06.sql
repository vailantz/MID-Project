WITH rooms AS (
 SELECT area,count(*) AS listings,avg(cents)/100.0 AS mean_eur FROM budget GROUP BY area
), venues AS (
 SELECT area,count(DISTINCT rid) AS restaurants FROM budget JOIN nearby USING(lid) GROUP BY area
)
SELECT rooms.*,coalesce(restaurants,0) AS restaurants
FROM rooms LEFT JOIN venues ON rooms.area IS venues.area ORDER BY rooms.area NULLS LAST;
