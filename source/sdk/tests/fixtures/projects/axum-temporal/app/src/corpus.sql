SET TIME ZONE 'Asia/Kathmandu';

INSERT INTO log.instruments (id, calibrated, installed, tick)
VALUES ('10000000-0000-0000-0000-000000000001', '2025-01-01T01:00:00.999999+02:00', '2023-07-01',
        '2024-12-31T23:59:59.000003-01:00');

-- The largest ID is newest. The two oldest observations tie exactly.
INSERT INTO log.observations (id, instrument, observed, reviewed, note)
SELECT ('00000000-0000-0000-0000-' || lpad(n::text, 12, '0'))::uuid,
       '10000000-0000-0000-0000-000000000001',
       CASE
           WHEN n = 51 THEN '2025-01-01T00:00:02Z'::timestamptz
           WHEN n = 50 THEN '2025-01-01T00:00:01.123Z'::timestamptz
           ELSE '2025-01-01T00:00:00.777900Z'::timestamptz + greatest(n, 2) * interval '1 microsecond'
       END,
       CASE WHEN n % 2 = 0 THEN '2025-01-01T03:30:00.000098+03:30'::timestamptz END,
       '2025-01-01T03:30:00.000098+03:30'
FROM generate_series(1, 51) AS n;

DO $$
BEGIN
    ASSERT (SELECT count(*) FROM log.observations) = 51;
    ASSERT (SELECT count(DISTINCT observed) FROM log.observations) = 50;
    ASSERT (SELECT to_jsonb(min(observed)) FROM log.observations)
        = '"2025-01-01T05:45:00.777902+05:45"'::jsonb;
END $$;
