SELECT lid,title,eur,count(*) AS restaurants,count(rating) AS rated,
 avg(rating) AS mean_rating,round(min(metres),1) AS nearest_m
FROM budget JOIN nearby USING(lid)
WHERE portuguese=1 GROUP BY lid,title,eur
ORDER BY eur,mean_rating DESC,min(metres),lid;
