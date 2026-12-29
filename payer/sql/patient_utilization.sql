-- A finished encounter may appear on many lines. Count it once, independently of EOB volume.
WITH activity AS (
    SELECT snapshot_id,patient_key,eob_key,cast(NULL AS STRING) AS visit
    FROM silver_claim WHERE status='active' AND patient_key IS NOT NULL
    UNION ALL
    SELECT snapshot_id,patient_key,NULL,encounter_key
    FROM silver_encounter WHERE status='finished' AND patient_key IS NOT NULL
)
SELECT snapshot_id,patient_key,count(DISTINCT eob_key) AS active_eobs,
       count(DISTINCT visit) AS encounter_count
FROM activity GROUP BY snapshot_id,patient_key
