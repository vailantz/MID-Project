WITH sites AS (
 SELECT lid,count(*) AS n FROM culture WHERE metres<500 GROUP BY lid
), ratings AS (
 SELECT lid,avg(rating) AS y FROM nearby GROUP BY lid HAVING count(rating)>0
)
SELECT count(*) AS listings, avg(n) AS mean_sites, pearson(1.0*food/texts,y) AS correlation
FROM feedback JOIN ratings USING(lid) JOIN sites USING(lid) WHERE texts>0;
