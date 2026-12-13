SELECT json_build_array(v.visit_id::text,v.person_id::text,p.display_name,
 to_char(v.visited_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
 to_char(v.visited_at AT TIME ZONE 'Europe/Lisbon','YYYY-MM-DD"T"HH24:MI:SS.US'),
 to_char(v.visited_at AT TIME ZONE 'Europe/Lisbon','YYYY-MM'),v.party_size,
 v.establishment_id::text,v.cultural_place_id,(r.reservation_id IS NOT NULL)::int)
FROM tiago_lab.visit v JOIN tiago_lab.person p USING(person_id)
LEFT JOIN tiago_lab.reservation r ON r.reservation_id=v.reservation_id
 AND r.person_id=v.person_id AND r.establishment_id=v.establishment_id AND r.status='fulfilled'
