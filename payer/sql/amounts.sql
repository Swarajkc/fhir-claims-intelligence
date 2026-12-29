-- Keep branches disjoint and preserve zero-based element positions.
WITH components AS (
    SELECT snapshot_id,k AS eob_key,bronze_key,concat('$.total[',pos,']') AS source_path,
           'HEADER' AS amount_scope,CAST(NULL AS INT) AS line_sequence,
           a.category.coding AS category_codings,a.amount AS money
    FROM eob_input LATERAL VIEW posexplode(r.total) e AS pos,a
    UNION ALL
    SELECT snapshot_id,k,bronze_key,concat('$.adjudication[',pos,']'),'HEADER',NULL,
           a.category.coding,a.amount
    FROM eob_input LATERAL VIEW posexplode(r.adjudication) e AS pos,a
    UNION ALL
    SELECT snapshot_id,k,bronze_key,'$.payment.amount','HEADER',NULL,NULL,r.payment.amount
    FROM eob_input WHERE r.payment.amount IS NOT NULL
    UNION ALL
    SELECT snapshot_id,eob_key,bronze_key,concat(line_path,'.adjudication[',ix,']'),
           'LINE',line_sequence,a.category.coding,a.amount
    FROM line_input LATERAL VIEW posexplode(item.adjudication) e AS ix,a
), labeled AS (
    SELECT *,array_distinct(array_compact(transform(category_codings,c ->
        CASE
          WHEN c.system='http://terminology.hl7.org/CodeSystem/adjudication'
               AND c.code IN ('submitted','eligible','benefit','deductible','copay') THEN upper(c.code)
          WHEN c.system='http://hl7.org/fhir/us/carin-bb/CodeSystem/C4BBAdjudication' THEN
             CASE c.code WHEN 'paidtoprovider' THEN 'PAID_TO_PROVIDER'
                         WHEN 'paidbypatient' THEN 'PAID_BY_PATIENT'
                         WHEN 'memberliability' THEN 'MEMBER_LIABILITY' END
          WHEN c.system='https://bluebutton.cms.gov/resources/codesystem/adjudication'
            AND amount_scope='LINE' THEN
             CASE c.code
               WHEN 'https://bluebutton.cms.gov/resources/variables/line_alowd_chrg_amt' THEN 'CMS_ALLOWED'
               WHEN 'https://bluebutton.cms.gov/resources/variables/line_sbmtd_chrg_amt' THEN 'SUBMITTED'
               WHEN 'https://bluebutton.cms.gov/resources/variables/line_prvdr_pmt_amt' THEN 'CMS_PROVIDER_PAYMENT'
               WHEN 'https://bluebutton.cms.gov/resources/variables/line_coinsrnc_amt' THEN 'CMS_COINSURANCE'
               WHEN 'https://bluebutton.cms.gov/resources/variables/line_bene_ptb_ddctbl_amt' THEN 'CMS_PART_B_DEDUCTIBLE'
             END
        END))) AS labels
    FROM components
)
SELECT snapshot_id,eob_key,bronze_key,source_path,amount_scope,line_sequence,category_codings,
       CASE WHEN source_path='$.payment.amount' THEN 'REPORTED_PAYMENT'
            WHEN size(labels)=1 THEN try_element_at(labels,1)
            WHEN size(labels)>1 THEN 'AMBIGUOUS' ELSE 'UNMAPPED' END AS metric_code,
       money.value AS raw_value, money.currency AS currency, money IS NOT NULL AS has_money
FROM labeled
