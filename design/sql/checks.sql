-- Spark SQL. Bind snapshot_id with spark.sql(..., args={"snapshot_id": ...}).
-- Each named SELECT returns exceptions only. Use the active snapshot for both sides.
-- check: header_keys
SELECT eob_key FROM silver_claim WHERE snapshot_id = :snapshot_id
GROUP BY eob_key HAVING eob_key IS NULL OR count(*) <> 1;

-- check: line_keys
SELECT eob_key, line_sequence FROM silver_claim_line WHERE snapshot_id = :snapshot_id
GROUP BY eob_key, line_sequence
HAVING line_sequence IS NULL OR line_sequence < 1 OR count(*) <> 1;

-- check: line_parents
SELECT l.eob_key FROM silver_claim_line l LEFT ANTI JOIN silver_claim h
ON h.snapshot_id = l.snapshot_id AND h.eob_key = l.eob_key
WHERE l.snapshot_id = :snapshot_id;

-- check: coverage_owner
SELECT b.eob_key FROM silver_claim_coverage b LEFT JOIN silver_coverage c
ON c.snapshot_id = b.snapshot_id AND c.coverage_key = b.coverage_key
WHERE b.snapshot_id = :snapshot_id AND b.coverage_key IS NOT NULL
AND (c.coverage_key IS NULL OR
     (c.origin = 'CONTAINED' AND NOT (c.owner_eob_key <=> b.eob_key)));

-- check: one_header_amount
SELECT eob_key, metric_code, currency FROM silver_amount
WHERE snapshot_id = :snapshot_id AND amount_scope = 'HEADER' AND eligibility = 'INCLUDE'
GROUP BY eob_key, metric_code, currency
HAVING count(*) <> 1 OR count(amount_value) <> 1 OR currency IS NULL;

-- check: header_summary
WITH expected AS (
  SELECT billing_month, status, outcome, claim_type, count(*) AS n, count_if(financial_scope) AS f
  FROM silver_claim WHERE snapshot_id = :snapshot_id
  GROUP BY billing_month, status, outcome, claim_type
), actual AS (
  SELECT billing_month, status, outcome, claim_type, eob_count AS n, finance_scope_count AS f
  FROM gold_claims_summary WHERE snapshot_id = :snapshot_id
)
(SELECT * FROM expected EXCEPT ALL SELECT * FROM actual)
UNION ALL (SELECT * FROM actual EXCEPT ALL SELECT * FROM expected);

-- check: money_by_month
WITH expected AS (
  SELECT h.billing_month, a.metric_code, a.currency, sum(a.amount_value) AS amount,
         count(DISTINCT a.eob_key) AS n, count_if(a.amount_value = 0) AS zero_n,
         count_if(a.metric_code = 'REPORTED_PAYMENT' AND h.payment_date IS NOT NULL) AS dated_n
  FROM silver_amount a INNER JOIN silver_claim h
    ON h.snapshot_id = a.snapshot_id AND h.eob_key = a.eob_key
  WHERE h.snapshot_id = :snapshot_id AND h.financial_scope
    AND a.amount_scope = 'HEADER' AND a.eligibility = 'INCLUDE'
  GROUP BY h.billing_month, a.metric_code, a.currency
), actual AS (
  SELECT billing_month, metric_code, currency, total_value, observed_eobs, zero_eobs, dated_payments
  FROM gold_monthly_expenditure WHERE snapshot_id = :snapshot_id
)
(SELECT * FROM expected EXCEPT ALL SELECT * FROM actual)
UNION ALL (SELECT * FROM actual EXCEPT ALL SELECT * FROM expected);

-- check: service_lines
WITH expected AS (
  SELECT l.service_month, l.service_group, count(*) AS n, count(DISTINCT l.eob_key) AS eobs
  FROM silver_claim_line l JOIN silver_claim h
    ON l.snapshot_id = h.snapshot_id AND l.eob_key = h.eob_key
  WHERE h.snapshot_id = :snapshot_id AND h.status = 'active'
  GROUP BY l.service_month, l.service_group
), actual AS (
  SELECT service_month, service_group, line_count, distinct_eobs
  FROM gold_service_category WHERE snapshot_id = :snapshot_id
)
(SELECT * FROM expected EXCEPT ALL SELECT * FROM actual)
UNION ALL (SELECT * FROM actual EXCEPT ALL SELECT * FROM expected);

-- check: provider_volume
WITH h AS (
  SELECT billing_month, count(*) AS n FROM silver_claim
  WHERE snapshot_id = :snapshot_id AND status = 'active' GROUP BY billing_month
), g AS (
  SELECT billing_month, sum(active_eobs) AS n FROM gold_provider_analytics
  WHERE snapshot_id = :snapshot_id GROUP BY billing_month
)
SELECT billing_month FROM h FULL OUTER JOIN g USING (billing_month) WHERE NOT (h.n <=> g.n);

-- check: patient_utilization
WITH h AS (
  SELECT patient_key, count(DISTINCT eob_key) AS n FROM silver_claim
  WHERE snapshot_id = :snapshot_id AND patient_key IS NOT NULL AND status = 'active'
  GROUP BY patient_key
), e AS (
  SELECT patient_key, count(DISTINCT encounter_key) AS visits FROM silver_encounter
  WHERE snapshot_id = :snapshot_id AND patient_key IS NOT NULL AND status = 'finished'
  GROUP BY patient_key
), expected AS (
  SELECT patient_key, coalesce(h.n, 0), coalesce(e.visits, 0)
  FROM h FULL OUTER JOIN e USING (patient_key)
), actual AS (
  SELECT patient_key, active_eobs, encounter_count FROM gold_patient_utilization
  WHERE snapshot_id = :snapshot_id
)
(SELECT * FROM expected EXCEPT ALL SELECT * FROM actual)
UNION ALL (SELECT * FROM actual EXCEPT ALL SELECT * FROM expected);

-- check: quality_fractions
SELECT rule_code FROM gold_claims_data_quality
WHERE snapshot_id = :snapshot_id AND (
  affected < 0 OR denominator < 0 OR affected > denominator OR
  NOT (rate <=> cast(try_divide(affected, denominator) AS DECIMAL(20,10)))
);

-- check: bronze_window
-- ops_release.batch_id identifies the five source windows for this small MVP.
SELECT b.resource_type FROM ops_batch b
JOIN ops_release r ON r.batch_id = b.batch_id AND r.source_system = b.source_system
WHERE r.snapshot_id = :snapshot_id AND (
  b.state <> 'COMPLETE' OR
  b.entries_seen <> b.inserted_rows + b.replay_rows + b.rejected_entries OR
  b.entries_seen <> b.distinct_identified_versions + b.missing_id_entries + b.repeated_version_entries OR
  least(b.entries_seen, b.inserted_rows, b.replay_rows, b.rejected_entries,
        b.distinct_identified_versions, b.missing_id_entries, b.repeated_version_entries) < 0
)
UNION ALL
SELECT required.resource_type FROM VALUES ('ExplanationOfBenefit'), ('Claim'), ('Coverage'),
   ('Encounter'), ('Patient') AS required(resource_type)
LEFT ANTI JOIN (
  SELECT b.resource_type FROM ops_batch b JOIN ops_release r
  ON r.batch_id = b.batch_id AND r.source_system = b.source_system
  WHERE r.snapshot_id = :snapshot_id
) actual ON actual.resource_type = required.resource_type;

-- check: current_eob_disposition
-- review_current_eob is the temporary set of current source keys pinned by the manifest,
-- before required-element validation. It is not the entire version history.
WITH expected AS (
  SELECT bronze_key FROM review_current_eob WHERE snapshot_id = :snapshot_id
), actual AS (
  SELECT bronze_key FROM silver_claim WHERE snapshot_id = :snapshot_id
  UNION ALL
  SELECT bronze_key FROM dq_quarantine WHERE snapshot_id = :snapshot_id
    AND resource_type = 'ExplanationOfBenefit' AND entity_path = '$' AND bronze_key IS NOT NULL
  UNION ALL
  SELECT bronze_key FROM dq_issue WHERE snapshot_id = :snapshot_id
    AND resource_type = 'ExplanationOfBenefit' AND rule_code = 'OUT_OF_SCOPE_USE' AND entity_path = '$'
)
(SELECT * FROM expected EXCEPT ALL SELECT * FROM actual)
UNION ALL (SELECT * FROM actual EXCEPT ALL SELECT * FROM expected);
