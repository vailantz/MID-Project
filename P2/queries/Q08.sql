SELECT DISTINCT pid,representative,month,sid,place,lid,title,round(metres,1) AS distance_m
FROM visit JOIN mixed_month USING(pid,month) JOIN heritage USING(sid) JOIN listing USING(lid)
ORDER BY pid,month,sid,lid;
