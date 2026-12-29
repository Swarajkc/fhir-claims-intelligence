-- One EOB can point to a submission. Compare patient identities before linking.
WITH links AS (
  SELECT h.*, q.request_key AS candidate, q.patient_key AS request_patient,
         CASE WHEN h.patient_key = q.patient_key THEN q.request_key END AS verified_request
  FROM eob_input h LEFT JOIN silver_claim_request q
    ON h.snapshot_id=q.snapshot_id AND concat(h.source_system,'|',h.request_ref)=q.request_key
), ranked AS (
  SELECT *, count_if(r.status='active') OVER (PARTITION BY verified_request) AS active_reports
  FROM links
)
SELECT snapshot_id, source_system, bronze_key, resource_id, k AS eob_key,
       verified_request AS request_key,
       CASE WHEN verified_request IS NOT NULL THEN 'RESOLVED'
            WHEN candidate IS NOT NULL THEN 'PATIENT_UNVERIFIED'
            WHEN request_ref IS NOT NULL THEN 'NOT_LOADED' ELSE request_state END AS request_link,
       patient_key, patient_link, split_part(provider_ref,'/',1) AS provider_type, provider_ref,
       provider_link, insurer_ref, insurer_link, r.status, r.outcome, r.use AS use_code,
       CASE WHEN try_element_at(r.type.coding,1).code IN
                 ('professional','institutional','pharmacy','oral','vision')
            THEN try_element_at(r.type.coding,1).code ELSE 'UNKNOWN' END AS claim_type,
       coalesce(r.type.coding,array()) AS type_codings, r.created AS created_text, created_at,
       billable_start,billable_end,billing_month,payment_date,
       CASE WHEN size(ids)>0 THEN sha2(to_json(ids),256) END AS identifier_group,
       coalesce(size(r.item),0) AS item_count,
       r.status='active' AND r.outcome='complete' AND
          (verified_request IS NULL OR active_reports=1) AS financial_scope
FROM ranked
