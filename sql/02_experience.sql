-- Among jobs NOT marked senior, how many years of experience do they require?
WITH buckets AS (
    SELECT
        family,
        CASE
            WHEN min_years IS NULL THEN 'None stated'
            WHEN min_years <= 1 THEN '0-1 years'
            WHEN min_years = 2 THEN '2 years'
            WHEN min_years <= 4 THEN '3-4 years'
            ELSE '5+ years'
        END AS required
    FROM jobs
    WHERE NOT is_senior
)
SELECT
    family,
    required,
    count(*) AS postings,
    round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY family), 1) AS pct_of_family
FROM buckets
GROUP BY family, required
UNION ALL
SELECT 'All non-senior', required, count(*), round(100.0 * count(*) / sum(count(*)) OVER (), 1)
FROM buckets
GROUP BY required
ORDER BY family, required;
