-- How many data jobs are titled entry-level at all?
SELECT
    title_level,
    count(*) AS postings,
    round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct
FROM jobs
GROUP BY title_level
ORDER BY postings DESC;
