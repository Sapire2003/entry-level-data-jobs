-- How many postings ask candidates to use AI tools, and where the work happens.
SELECT
    CASE WHEN is_senior THEN 'Senior' ELSE 'Not senior' END AS level,
    count(*) AS postings,
    round(100.0 * avg(asks_for_ai_tools::INT), 1) AS pct_ask_for_ai_tools,
    round(100.0 * avg((work_arrangement = 'remote')::INT), 1) AS pct_remote,
    round(100.0 * avg((work_arrangement = 'hybrid')::INT), 1) AS pct_hybrid,
    round(100.0 * avg((work_arrangement = 'onsite')::INT), 1) AS pct_onsite,
    round(100.0 * avg((degree_min IN ('masters', 'phd'))::INT), 1) AS pct_require_grad_degree
FROM jobs
GROUP BY ALL
ORDER BY level;
