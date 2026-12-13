SELECT lid,title,rid,venue,rating,round(metres,1) AS distance_m
FROM listing JOIN nearby USING(lid)
WHERE lid=:listing ORDER BY metres,rid;
