SELECT snapshot_id,billing_month,status,outcome,claim_type,
       count(*) AS eob_count,count_if(financial_scope) AS finance_scope_count
FROM silver_claim
GROUP BY snapshot_id,billing_month,status,outcome,claim_type
