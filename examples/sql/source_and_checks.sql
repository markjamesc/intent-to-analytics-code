-- MySQL 8 illustration. Existing InnoDB tables are assumed:
-- observations(row_id VARCHAR, entity VARCHAR, event_date DATE, events DOUBLE, exposure DOUBLE)
-- entities(entity VARCHAR, class VARCHAR)
-- row_id identifies a physical observation; entity is allowed to repeat.
-- entities must have exactly one row per entity. No analytical metrics in SQL.
-- Run this entire file on one connection. Do not export final data unless EVERY
-- gate row passes. The SELECTs expose failures; a client/runner must enforce them.
-- The transaction keeps the source snapshot consistent. Run corresponding R checks
-- against the actual received export too; this query cannot certify its transport.

SET TRANSACTION ISOLATION LEVEL REPEATABLE READ;
START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY;

-- Source delivery: retain original fields and lookup classification.
SELECT o.row_id, o.entity, o.event_date, o.events, o.exposure, e.class
FROM observations AS o
LEFT JOIN entities AS e ON e.entity = o.entity
ORDER BY o.row_id;

-- Source Gate: aggregation here evaluates source quality, not business metrics.
WITH extract AS (
    SELECT o.row_id, o.entity, o.event_date, o.events, o.exposure, e.class
    FROM observations AS o
    LEFT JOIN entities AS e ON e.entity = o.entity
), checks AS (
    SELECT 'source_not_empty' AS check_name,
           IF((SELECT COUNT(*) FROM observations) > 0, 0, 1) AS violations
    UNION ALL
    SELECT 'source_physical_keys_unique', COUNT(*)
    FROM (SELECT row_id FROM observations GROUP BY row_id HAVING COUNT(*) > 1) AS duplicates
    UNION ALL
    SELECT 'source_keys_present', COUNT(*) FROM observations
    WHERE row_id IS NULL OR TRIM(row_id) = '' OR entity IS NULL OR TRIM(entity) = ''
    UNION ALL
    SELECT 'lookup_keys_unique', COUNT(*)
    FROM (SELECT entity FROM entities GROUP BY entity HAVING COUNT(*) > 1) AS duplicates
    UNION ALL
    SELECT 'lookup_keys_present', COUNT(*) FROM entities
    WHERE entity IS NULL OR TRIM(entity) = ''
    UNION ALL
    SELECT 'lookup_coverage', COUNT(*) FROM observations AS o
    WHERE NOT EXISTS (SELECT 1 FROM entities AS e WHERE e.entity = o.entity)
    UNION ALL
    SELECT 'lookup_class_present', COUNT(*) FROM entities
    WHERE class IS NULL OR TRIM(class) = ''
    UNION ALL
    SELECT 'no_row_multiplication_or_loss',
           ABS((SELECT COUNT(*) FROM extract) - (SELECT COUNT(*) FROM observations))
    UNION ALL
    SELECT 'extract_keys_unique', COUNT(*)
    FROM (SELECT row_id FROM extract GROUP BY row_id HAVING COUNT(*) > 1) AS duplicates
    UNION ALL
    SELECT 'source_keys_delivered', COUNT(*) FROM observations AS o
    WHERE NOT EXISTS (SELECT 1 FROM extract AS x WHERE x.row_id = o.row_id)
    UNION ALL
    SELECT 'no_unexpected_keys', COUNT(*) FROM extract AS x
    WHERE NOT EXISTS (SELECT 1 FROM observations AS o WHERE o.row_id = x.row_id)
    UNION ALL
    SELECT 'critical_values_preserved', COUNT(*)
    FROM observations AS o JOIN extract AS x ON x.row_id = o.row_id
    WHERE NOT (x.entity <=> o.entity) OR NOT (x.event_date <=> o.event_date)
       OR NOT (x.events <=> o.events) OR NOT (x.exposure <=> o.exposure)
    UNION ALL
    SELECT 'lookup_values_preserved', COUNT(*)
    FROM extract AS x JOIN entities AS e ON e.entity = x.entity
    WHERE NOT (x.class <=> e.class)
    UNION ALL
    SELECT 'dates_present', COUNT(*) FROM observations WHERE event_date IS NULL
)
SELECT check_name, violations,
       CASE WHEN violations = 0 THEN 'PASS' ELSE 'FAIL' END AS status
FROM checks ORDER BY check_name;

-- Source profile/lineage: record with the export; interpretation belongs in R.
SELECT DATABASE() AS source_database, @@version AS database_version,
       CURRENT_TIMESTAMP AS captured_at, @@session.time_zone AS session_time_zone,
       COUNT(*) AS source_rows, COUNT(DISTINCT entity) AS source_entities,
       MIN(event_date) AS first_date, MAX(event_date) AS last_date,
       SUM(events IS NULL) AS missing_events, SUM(exposure IS NULL) AS missing_exposure
FROM observations;

COMMIT;
