-- One row per data job, with the title-based role family and a single "is this senior?" flag.
-- Tables loaded by analyze.py: postings, fields (one row per posting), skills (one row per posting and skill).
CREATE OR REPLACE VIEW jobs AS
SELECT
    p.id,
    p.company,
    p.title,
    p.title_level,
    p.first_seen,
    p.last_seen,
    CASE
        WHEN regexp_matches(lower(p.title), 'analytics engineer') THEN 'Analytics engineer'
        WHEN regexp_matches(lower(p.title), 'data scien|decision scien') THEN 'Data scientist'
        WHEN regexp_matches(lower(p.title), 'product (analyst|analytics)') THEN 'Product analyst'
        WHEN regexp_matches(lower(p.title), 'business (analyst|analytics)') THEN 'Business analyst'
        ELSE 'Data analyst'
    END AS family,
    -- Senior if the title says so or the posting does
    (p.title_level = 'senior' OR coalesce(f.level_stated, '') = 'senior') AS is_senior,
    f.level_stated,
    f.min_years,
    f.degree_min,
    f.degree_or_experience_ok,
    f.salary_min,
    f.salary_max,
    f.work_arrangement,
    f.asks_for_ai_tools
FROM postings p
JOIN fields f USING (id)
WHERE coalesce(f.role_family, '') <> 'other';  -- the AI drops titles that matched but aren't data jobs
