WITH places AS (
 SELECT *,row_number() OVER (PARTITION BY lid ORDER BY metres,sid) AS rank
 FROM heritage
), venues AS (
 SELECT lid,count(*) AS restaurants,avg(rating) AS mean_rating FROM nearby
 WHERE rating>=4.0 GROUP BY lid
)
SELECT lid,title,eur,quiet AS matches,snippet,sid,place,round(metres,1) AS distance_m,
 raw_phone,phone,restaurants,mean_rating
FROM offers JOIN feedback USING(lid) JOIN places USING(lid) JOIN venues USING(lid)
WHERE rank=1 AND quiet>=1
ORDER BY matches DESC,metres,lid;
