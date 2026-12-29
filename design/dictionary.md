# Table contracts

This proposed dictionary is generated from [model.json](model.json). Each primary key is a logical uniqueness rule. Relationships use the same snapshot. The local API receives only approved aggregate projections. All other records stay private.

## bronze_patient

One distinct raw Patient payload for a source identity and version.

**Logical key** &nbsp; `bronze_key`

**Access** &nbsp; `restricted`

| Column | Spark SQL type | Required |
|---|---|---|
| `bronze_key` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `resource_type` | `STRING` | Yes |
| `resource_id` | `STRING` | No |
| `source_version` | `STRING` | No |
| `source_updated_at` | `TIMESTAMP` | No |
| `raw_json` | `STRING` | Yes |
| `raw_sha256` | `STRING` | Yes |
| `extraction_timestamp` | `TIMESTAMP` | Yes |
| `ingestion_date` | `DATE` | Yes |
| `batch_id` | `STRING` | Yes |
| `page_number` | `INT` | Yes |
| `entry_position` | `INT` | Yes |
| `search_mode` | `STRING` | Yes |

## bronze_eob

One distinct raw ExplanationOfBenefit payload for a source identity and version.

**Logical key** &nbsp; `bronze_key`

**Access** &nbsp; `restricted`

| Column | Spark SQL type | Required |
|---|---|---|
| `bronze_key` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `resource_type` | `STRING` | Yes |
| `resource_id` | `STRING` | No |
| `source_version` | `STRING` | No |
| `source_updated_at` | `TIMESTAMP` | No |
| `raw_json` | `STRING` | Yes |
| `raw_sha256` | `STRING` | Yes |
| `extraction_timestamp` | `TIMESTAMP` | Yes |
| `ingestion_date` | `DATE` | Yes |
| `batch_id` | `STRING` | Yes |
| `page_number` | `INT` | Yes |
| `entry_position` | `INT` | Yes |
| `search_mode` | `STRING` | Yes |

## bronze_claim

One distinct raw Claim payload for a source identity and version.

**Logical key** &nbsp; `bronze_key`

**Access** &nbsp; `restricted`

| Column | Spark SQL type | Required |
|---|---|---|
| `bronze_key` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `resource_type` | `STRING` | Yes |
| `resource_id` | `STRING` | No |
| `source_version` | `STRING` | No |
| `source_updated_at` | `TIMESTAMP` | No |
| `raw_json` | `STRING` | Yes |
| `raw_sha256` | `STRING` | Yes |
| `extraction_timestamp` | `TIMESTAMP` | Yes |
| `ingestion_date` | `DATE` | Yes |
| `batch_id` | `STRING` | Yes |
| `page_number` | `INT` | Yes |
| `entry_position` | `INT` | Yes |
| `search_mode` | `STRING` | Yes |

## bronze_coverage

One distinct raw Coverage payload for a source identity and version.

**Logical key** &nbsp; `bronze_key`

**Access** &nbsp; `restricted`

| Column | Spark SQL type | Required |
|---|---|---|
| `bronze_key` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `resource_type` | `STRING` | Yes |
| `resource_id` | `STRING` | No |
| `source_version` | `STRING` | No |
| `source_updated_at` | `TIMESTAMP` | No |
| `raw_json` | `STRING` | Yes |
| `raw_sha256` | `STRING` | Yes |
| `extraction_timestamp` | `TIMESTAMP` | Yes |
| `ingestion_date` | `DATE` | Yes |
| `batch_id` | `STRING` | Yes |
| `page_number` | `INT` | Yes |
| `entry_position` | `INT` | Yes |
| `search_mode` | `STRING` | Yes |

## bronze_encounter

One distinct raw Encounter payload for a source identity and version.

**Logical key** &nbsp; `bronze_key`

**Access** &nbsp; `restricted`

| Column | Spark SQL type | Required |
|---|---|---|
| `bronze_key` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `resource_type` | `STRING` | Yes |
| `resource_id` | `STRING` | No |
| `source_version` | `STRING` | No |
| `source_updated_at` | `TIMESTAMP` | No |
| `raw_json` | `STRING` | Yes |
| `raw_sha256` | `STRING` | Yes |
| `extraction_timestamp` | `TIMESTAMP` | Yes |
| `ingestion_date` | `DATE` | Yes |
| `batch_id` | `STRING` | Yes |
| `page_number` | `INT` | Yes |
| `entry_position` | `INT` | Yes |
| `search_mode` | `STRING` | Yes |

## silver_patient

One current Patient in the release.

**Logical key** &nbsp; `snapshot_id, patient_key`

**Access** &nbsp; `restricted`

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `bronze_key` | `STRING` | Yes |
| `resource_id` | `STRING` | Yes |
| `patient_key` | `STRING` | Yes |
| `active` | `BOOLEAN` | No |

## silver_claim_request

One current Claim submission. Only used for reconciliation.

**Logical key** &nbsp; `snapshot_id, request_key`

**Access** &nbsp; `restricted`

`snapshot_id, patient_key` → `silver_patient(snapshot_id, patient_key)` &nbsp; when_resolved

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `bronze_key` | `STRING` | Yes |
| `resource_id` | `STRING` | Yes |
| `request_key` | `STRING` | Yes |
| `patient_key` | `STRING` | No |
| `patient_link` | `STRING` | Yes |
| `provider_ref` | `STRING` | No |
| `status` | `STRING` | No |
| `use_code` | `STRING` | No |
| `created_at` | `TIMESTAMP` | No |
| `submitted_value` | `DECIMAL(34,16)` | No |
| `currency` | `STRING` | No |

## silver_claim

One accepted, current claim-use EOB, including headers without items.

**Logical key** &nbsp; `snapshot_id, eob_key`

**Access** &nbsp; `restricted`

`snapshot_id, patient_key` → `silver_patient(snapshot_id, patient_key)` &nbsp; when_resolved

`snapshot_id, request_key` → `silver_claim_request(snapshot_id, request_key)` &nbsp; when_resolved

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `bronze_key` | `STRING` | Yes |
| `resource_id` | `STRING` | Yes |
| `eob_key` | `STRING` | Yes |
| `request_key` | `STRING` | No |
| `request_link` | `STRING` | Yes |
| `patient_key` | `STRING` | No |
| `patient_link` | `STRING` | Yes |
| `provider_type` | `STRING` | No |
| `provider_ref` | `STRING` | No |
| `provider_link` | `STRING` | Yes |
| `insurer_ref` | `STRING` | No |
| `insurer_link` | `STRING` | Yes |
| `status` | `STRING` | Yes |
| `outcome` | `STRING` | Yes |
| `use_code` | `STRING` | Yes |
| `claim_type` | `STRING` | Yes |
| `type_codings` | `ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>>` | Yes |
| `created_text` | `STRING` | Yes |
| `created_at` | `TIMESTAMP` | No |
| `billable_start` | `DATE` | No |
| `billable_end` | `DATE` | No |
| `billing_month` | `STRING` | Yes |
| `payment_date` | `DATE` | No |
| `identifier_group` | `STRING` | No |
| `item_count` | `INT` | Yes |
| `financial_scope` | `BOOLEAN` | Yes |

## silver_claim_line

One accepted top-level EOB item, independent of its number of codings or amounts.

**Logical key** &nbsp; `snapshot_id, eob_key, line_sequence`

**Access** &nbsp; `restricted`

`snapshot_id, eob_key` → `silver_claim(snapshot_id, eob_key)` &nbsp; required

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `eob_key` | `STRING` | Yes |
| `line_sequence` | `INT` | Yes |
| `product_codings` | `ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>>` | No |
| `category_codings` | `ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>>` | No |
| `service_group` | `STRING` | Yes |
| `mapping_state` | `STRING` | Yes |
| `service_start` | `DATE` | No |
| `service_end` | `DATE` | No |
| `service_month` | `STRING` | Yes |
| `quantity` | `DECIMAL(34,16)` | No |
| `net_value` | `DECIMAL(34,16)` | No |
| `net_currency` | `STRING` | No |

## silver_coverage

One current standalone Coverage or one fragment in its owning EOB.

**Logical key** &nbsp; `snapshot_id, coverage_key`

**Access** &nbsp; `restricted`

`snapshot_id, patient_key` → `silver_patient(snapshot_id, patient_key)` &nbsp; when_resolved

`snapshot_id, owner_eob_key` → `silver_claim(snapshot_id, eob_key)` &nbsp; when_contained

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `bronze_key` | `STRING` | Yes |
| `resource_id` | `STRING` | Yes |
| `coverage_key` | `STRING` | Yes |
| `owner_eob_key` | `STRING` | No |
| `origin` | `STRING` | Yes |
| `patient_key` | `STRING` | No |
| `beneficiary_link` | `STRING` | Yes |
| `status` | `STRING` | Yes |
| `coverage_type` | `ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>>` | No |
| `payor_refs` | `ARRAY<STRING>` | No |
| `period_start` | `DATE` | No |
| `period_end` | `DATE` | No |

## silver_claim_coverage

One EOB insurance entry, even with no resolved target.

**Logical key** &nbsp; `snapshot_id, eob_key, insurance_pos`

**Access** &nbsp; `restricted`

`snapshot_id, eob_key` → `silver_claim(snapshot_id, eob_key)` &nbsp; required

`snapshot_id, coverage_key` → `silver_coverage(snapshot_id, coverage_key)` &nbsp; when_resolved

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `eob_key` | `STRING` | Yes |
| `insurance_pos` | `INT` | Yes |
| `focal` | `BOOLEAN` | No |
| `coverage_key` | `STRING` | No |
| `link_state` | `STRING` | Yes |

## silver_encounter

One current Encounter. Patient linkage uses subject.

**Logical key** &nbsp; `snapshot_id, encounter_key`

**Access** &nbsp; `restricted`

`snapshot_id, patient_key` → `silver_patient(snapshot_id, patient_key)` &nbsp; when_resolved

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `bronze_key` | `STRING` | Yes |
| `resource_id` | `STRING` | Yes |
| `encounter_key` | `STRING` | Yes |
| `patient_key` | `STRING` | No |
| `subject_link` | `STRING` | Yes |
| `status` | `STRING` | Yes |
| `class_system` | `STRING` | No |
| `class_code` | `STRING` | No |
| `start_ts` | `TIMESTAMP` | No |
| `end_ts` | `TIMESTAMP` | No |
| `service_provider_ref` | `STRING` | No |

## silver_line_encounter

One encounter reference occurrence on an accepted EOB item.

**Logical key** &nbsp; `snapshot_id, eob_key, line_sequence, ref_pos`

**Access** &nbsp; `restricted`

`snapshot_id, eob_key, line_sequence` → `silver_claim_line(snapshot_id, eob_key, line_sequence)` &nbsp; required

`snapshot_id, encounter_key` → `silver_encounter(snapshot_id, encounter_key)` &nbsp; when_resolved

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `eob_key` | `STRING` | Yes |
| `line_sequence` | `INT` | Yes |
| `ref_pos` | `INT` | Yes |
| `encounter_key` | `STRING` | No |
| `link_state` | `STRING` | Yes |

## silver_amount

One EOB monetary or adjudication element, even if it has several codings or no value.

**Logical key** &nbsp; `snapshot_id, eob_key, source_path`

**Access** &nbsp; `restricted`

`snapshot_id, eob_key` → `silver_claim(snapshot_id, eob_key)` &nbsp; required

`snapshot_id, eob_key, line_sequence` → `silver_claim_line(snapshot_id, eob_key, line_sequence)` &nbsp; when_line

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `eob_key` | `STRING` | Yes |
| `source_path` | `STRING` | Yes |
| `amount_scope` | `STRING` | Yes |
| `line_sequence` | `INT` | No |
| `category_codings` | `ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>>` | No |
| `metric_code` | `STRING` | Yes |
| `raw_value` | `STRING` | No |
| `amount_value` | `DECIMAL(34,16)` | No |
| `currency` | `STRING` | No |
| `eligibility` | `STRING` | Yes |

## ref_service_category

One reviewed mapping by release, field role, coding system and code.

**Logical key** &nbsp; `map_version, field_role, code_system, code`

**Access** &nbsp; `restricted`

| Column | Spark SQL type | Required |
|---|---|---|
| `map_version` | `STRING` | Yes |
| `field_role` | `STRING` | Yes |
| `code_system` | `STRING` | Yes |
| `code` | `STRING` | Yes |
| `service_group` | `STRING` | Yes |
| `source_url` | `STRING` | Yes |
| `reviewed_on` | `DATE` | Yes |

## ops_batch

One source resource extraction window per attempted run.

**Logical key** &nbsp; `batch_id, source_system, resource_type`

**Access** &nbsp; `restricted`

| Column | Spark SQL type | Required |
|---|---|---|
| `batch_id` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `resource_type` | `STRING` | Yes |
| `window_start` | `TIMESTAMP` | No |
| `window_end` | `TIMESTAMP` | Yes |
| `run_kind` | `STRING` | Yes |
| `state` | `STRING` | Yes |
| `started_at` | `TIMESTAMP` | Yes |
| `completed_at` | `TIMESTAMP` | No |
| `page_count` | `BIGINT` | Yes |
| `entries_seen` | `BIGINT` | Yes |
| `inserted_rows` | `BIGINT` | Yes |
| `replay_rows` | `BIGINT` | Yes |
| `rejected_entries` | `BIGINT` | Yes |
| `error_code` | `STRING` | No |
| `distinct_identified_versions` | `BIGINT` | Yes |
| `missing_id_entries` | `BIGINT` | Yes |
| `repeated_version_entries` | `BIGINT` | Yes |
| `reported_total` | `BIGINT` | No |

## ops_release

One candidate or published cross-table snapshot.

**Logical key** &nbsp; `snapshot_id`

**Access** &nbsp; `restricted`

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `batch_id` | `STRING` | Yes |
| `as_of_utc` | `TIMESTAMP` | Yes |
| `map_version` | `STRING` | Yes |
| `rules_version` | `STRING` | Yes |
| `manifest_json` | `STRING` | Yes |
| `state` | `STRING` | Yes |
| `published_at` | `TIMESTAMP` | No |
| `check_failures` | `INT` | Yes |

## dq_quarantine

One rejected entity or entry at its original locator. Reasons are stored together.

**Logical key** &nbsp; `snapshot_id, rejection_key`

**Access** &nbsp; `restricted`

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `rejection_key` | `STRING` | Yes |
| `batch_id` | `STRING` | Yes |
| `source_system` | `STRING` | Yes |
| `resource_type` | `STRING` | Yes |
| `bronze_key` | `STRING` | No |
| `entity_path` | `STRING` | Yes |
| `reason_codes` | `ARRAY<STRING>` | Yes |
| `raw_entry_json` | `STRING` | No |
| `rejected_at` | `TIMESTAMP` | Yes |

## dq_issue

One rule hit for one source entity or child.

**Logical key** &nbsp; `snapshot_id, entity_key, rule_code`

**Access** &nbsp; `restricted`

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `entity_key` | `STRING` | Yes |
| `resource_type` | `STRING` | Yes |
| `entity_path` | `STRING` | Yes |
| `rule_code` | `STRING` | Yes |
| `severity` | `STRING` | Yes |
| `bronze_key` | `STRING` | No |
| `disposition` | `STRING` | Yes |

## gold_claims_summary

One billing month, EOB status, outcome and claim type.

**Logical key** &nbsp; `snapshot_id, billing_month, status, outcome, claim_type`

**Access** &nbsp; `aggregate`

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `billing_month` | `STRING` | Yes |
| `status` | `STRING` | Yes |
| `outcome` | `STRING` | Yes |
| `claim_type` | `STRING` | Yes |
| `eob_count` | `BIGINT` | Yes |
| `finance_scope_count` | `BIGINT` | Yes |

## gold_monthly_expenditure

One billing month, financial metric and currency. Only observed valid amounts.

**Logical key** &nbsp; `snapshot_id, billing_month, metric_code, currency`

**Access** &nbsp; `aggregate`

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `billing_month` | `STRING` | Yes |
| `metric_code` | `STRING` | Yes |
| `currency` | `STRING` | Yes |
| `total_value` | `DECIMAL(38,16)` | Yes |
| `observed_eobs` | `BIGINT` | Yes |
| `zero_eobs` | `BIGINT` | Yes |
| `dated_payments` | `BIGINT` | Yes |

## gold_patient_utilization

One resolved patient in the full snapshot with an active EOB or qualifying Encounter.

**Logical key** &nbsp; `snapshot_id, patient_key`

**Access** &nbsp; `distribution_only`

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `patient_key` | `STRING` | Yes |
| `active_eobs` | `BIGINT` | Yes |
| `encounter_count` | `BIGINT` | Yes |

## gold_provider_analytics

One billing month and typed provider alias. Unlinked records have explicit buckets.

**Logical key** &nbsp; `snapshot_id, billing_month, provider_type, provider_alias`

**Access** &nbsp; `aggregate`

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `billing_month` | `STRING` | Yes |
| `provider_type` | `STRING` | Yes |
| `provider_alias` | `STRING` | Yes |
| `active_eobs` | `BIGINT` | Yes |

## gold_service_category

One service month and category, including unmapped. Counts use accepted active lines.

**Logical key** &nbsp; `snapshot_id, service_month, service_group`

**Access** &nbsp; `aggregate`

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `service_month` | `STRING` | Yes |
| `service_group` | `STRING` | Yes |
| `line_count` | `BIGINT` | Yes |
| `distinct_eobs` | `BIGINT` | Yes |

## gold_claims_data_quality

One rule and population per snapshot. Populations can have different units.

**Logical key** &nbsp; `snapshot_id, rule_code, population`

**Access** &nbsp; `aggregate`

| Column | Spark SQL type | Required |
|---|---|---|
| `snapshot_id` | `STRING` | Yes |
| `rule_code` | `STRING` | Yes |
| `population` | `STRING` | Yes |
| `affected` | `BIGINT` | Yes |
| `denominator` | `BIGINT` | Yes |
| `rate` | `DECIMAL(20,10)` | No |
| `severity` | `STRING` | Yes |
