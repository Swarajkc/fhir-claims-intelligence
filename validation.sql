-- Offline SQLite 3 with JSON functions. validate.py binds the saved aggregate
-- profile to :doc in memory. All branches return a label, observed and expected.
WITH
inv AS (
  SELECT key AS name,
         value ->> 'reported' AS reported, value ->> 'matched' AS matched,
         value ->> 'distinct_ids' AS ids, value ->> 'missing_ids' AS missing,
         value ->> 'repeated_ids' AS repeated, value ->> 'more_pages' AS more,
         value ->> 'count_http' AS count_http, value ->> 'search_http' AS search_http,
         (SELECT SUM(p.value) FROM json_each(r.value, '$.page_rows') AS p) AS page_sum
  FROM json_each(:doc, '$.inventory') AS r
),
s AS (
  SELECT (SELECT matched FROM inv WHERE name = 'ExplanationOfBenefit') AS n,
         json_extract(:doc,'$.details.lines') AS lines,
         json_extract(:doc,'$.financial.payment') AS payments,
         json_extract(:doc,'$.top_level_fields.ExplanationOfBenefit') AS eob,
         json_extract(:doc,'$.overlap') AS cohort
),
ref AS (
  SELECT key AS name, value AS r FROM json_each(:doc, '$.references')
  WHERE key IN ('patient','provider','claim','coverage','encounter')
),
comparisons(label) AS (
  VALUES ('submitted_vs_claim'), ('submitted_vs_lines'), ('payment_vs_provider')
),
c AS (SELECT json_extract(:doc,'$.financial.usd_comparisons') AS v)
SELECT 'Required endpoints' AS test, COUNT(*) AS observed, 5 AS expected FROM inv
WHERE name IN ('Patient','ExplanationOfBenefit','Claim','Coverage','Encounter')
UNION ALL SELECT name || ' / HTTP and positive volume',
   (count_http = 200 AND search_http = 200 AND reported > 0 AND matched > 0), 1 FROM inv
UNION ALL SELECT name || ' / page sum', page_sum, matched FROM inv
UNION ALL SELECT name || ' / ID accounting', ids + missing + repeated, matched FROM inv
UNION ALL SELECT name || ' / distinct nonempty IDs', ids, matched FROM inv
UNION ALL SELECT name || ' / exhausted search vs count', matched, reported FROM inv WHERE more = 0
UNION ALL SELECT name || ' / bounded sample', matched <= reported, 1 FROM inv WHERE more = 1
UNION ALL SELECT 'EOB / status accounting', (SELECT SUM(value) FROM json_each(:doc,'$.details.eob_status')), n FROM s
UNION ALL SELECT 'EOB / outcome accounting', (SELECT SUM(value) FROM json_each(:doc,'$.details.eob_outcome')), n FROM s
UNION ALL SELECT 'EOB / header to line coverage', lines ->> 'headers_with_items', eob ->> 'item' FROM s
UNION ALL SELECT 'EOB / positive line volume', (lines ->> 'count') > 0, 1 FROM s
UNION ALL SELECT 'EOB / invalid line sequences', lines ->> 'bad_sequence', 0 FROM s
UNION ALL SELECT 'EOB / repeated sequences within a header', lines ->> 'headers_duplicate_sequence', 0 FROM s
UNION ALL SELECT 'EOB / payments bounded by header count',
   ((payments ->> 'with_date') <= (payments ->> 'numeric') AND (payments ->> 'numeric') <= n), 1 FROM s
UNION ALL SELECT 'Overlap / nested sample sizes',
   ((cohort ->> 'with_payment_date') <= (cohort ->> 'with_usd_amounts') AND
    (cohort ->> 'with_usd_amounts') <= (cohort ->> 'linked') AND
    (cohort ->> 'linked') <= n), 1 FROM s
UNION ALL SELECT 'Overlap / at least one linked USD example',
   (cohort ->> 'with_usd_amounts') > 0, 1 FROM s
UNION ALL SELECT 'Reference / ' || name || ' slots', r ->> 'nodes', n FROM ref CROSS JOIN s
  WHERE name IN ('patient','provider','claim')
UNION ALL SELECT 'Reference / ' || name || ' lookups',
   coalesce(r ->> 'included',0) + coalesce(r ->> 'unresolved_literal',0),
   coalesce(r ->> 'literal',0) FROM ref
UNION ALL SELECT 'Reference / ' || name || ' patient checks',
   coalesce(r ->> 'same_patient',0) + coalesce(r ->> 'different_patient',0) +
   coalesce(r ->> 'uncheckable_patient',0), coalesce(r ->> 'included',0) FROM ref
   WHERE name IN ('claim','coverage','encounter')
UNION ALL SELECT 'Finance / ' || label || ' partitions',
   coalesce(json_extract(v,'$.' || label || '_equal'),0) +
   coalesce(json_extract(v,'$.' || label || '_within_cent_only'),0) +
   coalesce(json_extract(v,'$.' || label || '_over_cent'),0),
   coalesce(json_extract(v,'$.' || label || '_comparable'),0)
   FROM comparisons CROSS JOIN c;
