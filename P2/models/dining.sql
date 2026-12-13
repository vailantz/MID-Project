SELECT json_build_array(e.establishment_id::text, e.name, e.average_rating,
 EXISTS(SELECT 1 FROM tiago_lab.establishment_label l WHERE l.establishment_id=e.establishment_id
        AND l.label='Portuguese')::int, e.latitude, e.longitude)
FROM tiago_lab.establishment e
