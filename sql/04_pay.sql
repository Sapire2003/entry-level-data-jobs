-- Posted pay: how often it's given, and the typical range, by role and level.
SELECT
    family,
    CASE WHEN is_senior THEN 'Senior' ELSE 'Not senior' END AS level,
    count(*) AS postings,
    round(100.0 * count(salary_min) / count(*), 1) AS pct_with_pay,
    median(salary_min) AS median_low_end,
    median(salary_max) AS median_high_end
FROM jobs
GROUP BY ALL
ORDER BY family, level;
