-- Map codes independently. Duplicate candidate codings may resolve to one shared group.
WITH codes AS (
  SELECT eob_key,line_sequence,'category' AS role,c.system,c.code
  FROM line_input LATERAL VIEW explode(item.category.coding) e AS c
  UNION ALL
  SELECT eob_key,line_sequence,'product',c.system,c.code
  FROM line_input LATERAL VIEW explode(item.productOrService.coding) e AS c
), mapped AS (
  SELECT eob_key,line_sequence,
         collect_set(IF(role='category',service_group,NULL)) AS categories,
         collect_set(IF(role='product',service_group,NULL)) AS products,
         max(IF(c.system LIKE '%data-absent-reason',1,0)) AS absent
  FROM codes c LEFT JOIN ref_service_category m
    ON m.field_role=c.role AND m.code_system=c.system AND m.code=c.code
  GROUP BY eob_key,line_sequence
), selected AS (
  SELECT l.*,CASE WHEN size(categories)>0 THEN categories ELSE products END AS candidates,absent
  FROM line_input l LEFT JOIN mapped USING(eob_key,line_sequence)
), labeled AS (
  SELECT *,CASE WHEN size(candidates)=1 THEN 'MAPPED'
                WHEN size(candidates)>1 THEN 'AMBIGUOUS'
                WHEN absent=1 THEN 'ABSENT_REASON'
                WHEN absent IS NULL THEN 'MISSING' ELSE 'UNMAPPED' END AS mapping_state
  FROM selected
)
SELECT snapshot_id,eob_key,line_sequence,item.productOrService.coding AS product_codings,
       item.category.coding AS category_codings,
       IF(mapping_state='MAPPED',try_element_at(candidates,1),mapping_state) AS service_group,
       mapping_state,service_start,service_end,service_month,quantity,net_value,item.net.currency AS net_currency
FROM labeled
