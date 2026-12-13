SELECT lid,title,sid,place,category,round(metres,1) AS distance_m,raw_phone,phone
FROM listing JOIN heritage USING(lid)
WHERE lid=:listing ORDER BY metres,sid;
