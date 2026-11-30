-- Which skills do non-senior and senior postings name, and how often is each one required vs. preferred?
SELECT
    s.skill,
    CASE WHEN j.is_senior THEN 'Senior' ELSE 'Not senior' END AS level,
    count(DISTINCT j.id) AS postings,
    round(100.0 * count(DISTINCT j.id) / any_value(t.total), 1) AS pct_of_postings,
    round(100.0 * count(DISTINCT j.id) FILTER (WHERE s.kind = 'required') / any_value(t.total), 1) AS pct_required
FROM skills s
JOIN jobs j USING (id)
JOIN (SELECT is_senior, count(*) AS total FROM jobs GROUP BY is_senior) t USING (is_senior)
GROUP BY ALL
ORDER BY level, postings DESC;
