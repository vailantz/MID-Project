SELECT lid,title,sid,place,eur,round(metres,1) AS distance_m,raw_phone,phone
FROM budget JOIN heritage USING(lid)
WHERE capacity>=2 AND category='monument' AND parish='Santa Maria Maior'
ORDER BY sid,cents,metres,lid;
