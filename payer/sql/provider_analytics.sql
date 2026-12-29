WITH base AS (
  SELECT snapshot_id,billing_month,coalesce(provider_type,'UNKNOWN') AS provider_type,
         CASE WHEN provider_ref IS NULL THEN 'UNLINKED'
              ELSE concat('P-',upper(substr(sha2(concat(source_system,'|',provider_ref),256),1,10)))
         END AS provider_alias
  FROM silver_claim WHERE status='active'
)
SELECT snapshot_id,billing_month,provider_type,provider_alias,count(*) AS active_eobs
FROM base GROUP BY snapshot_id,billing_month,provider_type,provider_alias
