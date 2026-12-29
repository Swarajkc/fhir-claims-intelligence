-- Only compare complete, single-currency, unambiguous amounts.
WITH submitted AS (
  SELECT a.eob_key,a.amount_value,c.bronze_key,c.request_key,c.item_count
  FROM silver_amount a JOIN silver_claim c USING(snapshot_id,eob_key)
  WHERE a.metric_code='SUBMITTED' AND a.currency='USD'
    AND a.amount_scope='HEADER' AND a.eligibility='INCLUDE'
), detail AS (
  SELECT eob_key,count(DISTINCT line_sequence) AS lines,sum(amount_value) AS line_sum
  FROM silver_amount
  WHERE amount_scope='LINE' AND currency='USD' AND eligibility='INCLUDE' AND metric_code='SUBMITTED'
  GROUP BY eob_key
)
SELECT t.bronze_key,t.eob_key,
       IF(q.currency='USD',abs(t.amount_value-q.submitted_value)>0.01BD,NULL) AS claim_disagrees,
       IF(t.item_count=d.lines,abs(cast(t.amount_value AS DECIMAL(36,16))-
               cast(d.line_sum AS DECIMAL(36,16)))>0.01BD,NULL) AS lines_disagree
FROM submitted t LEFT JOIN silver_claim_request q ON t.request_key=q.request_key
LEFT JOIN detail d ON d.eob_key=t.eob_key
