-- Never join items to this relation. Billing month is separate from the actual payment date.
SELECT a.snapshot_id,h.billing_month,a.metric_code,a.currency,
       sum(a.amount_value) AS total_value,count(*) AS observed_eobs,
       count_if(a.amount_value=0) AS zero_eobs,
       count_if(a.metric_code='REPORTED_PAYMENT' AND h.payment_date IS NOT NULL) AS dated_payments
FROM silver_amount a JOIN silver_claim h USING(snapshot_id,eob_key)
WHERE h.financial_scope AND a.eligibility='INCLUDE' AND a.amount_scope='HEADER'
GROUP BY a.snapshot_id,h.billing_month,a.metric_code,a.currency
