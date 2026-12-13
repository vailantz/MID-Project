WITH places AS (
 SELECT *,row_number() OVER (PARTITION BY lid ORDER BY metres,sid) AS rank
 FROM heritage WHERE metres<350 AND phone IS NOT NULL
), venues AS (
 SELECT lid,count(*) AS restaurants,avg(rating) AS mean_rating FROM nearby
 WHERE rating>=4.2 AND portuguese=1 AND metres<350 GROUP BY lid HAVING count(*)>=2
)
SELECT lid,title,eur,calm AS matches,sid,place,round(metres,1) AS distance_m,
 raw_phone,phone,restaurants,mean_rating
FROM offers JOIN feedback USING(lid) JOIN places USING(lid) JOIN venues USING(lid)
WHERE rank=1 AND calm>=2 AND capacity>=3 AND wifi=1 AND cents<=18000
ORDER BY mean_rating DESC,cents,lid;
