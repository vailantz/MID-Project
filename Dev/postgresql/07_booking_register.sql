-- September bookings, including cancellations and no-shows.
SELECT r.reservation_id, e.name, r.status, r.party_size,
       r.scheduled_at AT TIME ZONE 'Europe/Lisbon' AS local_time,
       v.visit_id, v.party_size AS attended
FROM tiago_lab.reservation r
JOIN tiago_lab.establishment e USING (establishment_id)
LEFT JOIN tiago_lab.visit v USING (reservation_id)
WHERE r.scheduled_at >= TIMESTAMPTZ '2026-09-01 00:00:00 Europe/Lisbon'
  AND r.scheduled_at <  TIMESTAMPTZ '2026-10-01 00:00:00 Europe/Lisbon'
ORDER BY e.name, r.status, r.scheduled_at, r.reservation_id;
