SELECT l.snapshot_id,service_month,service_group,count(*) AS line_count,
       count(DISTINCT l.eob_key) AS distinct_eobs
FROM silver_claim_line l JOIN silver_claim c USING(snapshot_id,eob_key)
WHERE c.status='active'
GROUP BY l.snapshot_id,service_month,service_group
