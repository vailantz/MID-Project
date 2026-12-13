SELECT lid,title,rid,venue,capacity,eur,rating,round(metres,1) AS distance_m
FROM budget JOIN nearby USING(lid)
WHERE capacity>=4 ORDER BY cents,metres,lid,rid;
