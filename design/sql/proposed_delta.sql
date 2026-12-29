-- REVIEW ONLY. Unqualified names belong in a new isolated namespace.
-- Logical keys and cross-table checks are documented in dictionary.md.

-- One distinct raw Patient payload for a source identity and version.
-- Logical key (bronze_key)
CREATE TABLE `bronze_patient` (
  `bronze_key` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `resource_type` STRING NOT NULL,
  `resource_id` STRING,
  `source_version` STRING,
  `source_updated_at` TIMESTAMP,
  `raw_json` STRING NOT NULL,
  `raw_sha256` STRING NOT NULL,
  `extraction_timestamp` TIMESTAMP NOT NULL,
  `ingestion_date` DATE NOT NULL,
  `batch_id` STRING NOT NULL,
  `page_number` INT NOT NULL,
  `entry_position` INT NOT NULL,
  `search_mode` STRING NOT NULL
) USING DELTA;

-- One distinct raw ExplanationOfBenefit payload for a source identity and version.
-- Logical key (bronze_key)
CREATE TABLE `bronze_eob` (
  `bronze_key` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `resource_type` STRING NOT NULL,
  `resource_id` STRING,
  `source_version` STRING,
  `source_updated_at` TIMESTAMP,
  `raw_json` STRING NOT NULL,
  `raw_sha256` STRING NOT NULL,
  `extraction_timestamp` TIMESTAMP NOT NULL,
  `ingestion_date` DATE NOT NULL,
  `batch_id` STRING NOT NULL,
  `page_number` INT NOT NULL,
  `entry_position` INT NOT NULL,
  `search_mode` STRING NOT NULL
) USING DELTA;

-- One distinct raw Claim payload for a source identity and version.
-- Logical key (bronze_key)
CREATE TABLE `bronze_claim` (
  `bronze_key` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `resource_type` STRING NOT NULL,
  `resource_id` STRING,
  `source_version` STRING,
  `source_updated_at` TIMESTAMP,
  `raw_json` STRING NOT NULL,
  `raw_sha256` STRING NOT NULL,
  `extraction_timestamp` TIMESTAMP NOT NULL,
  `ingestion_date` DATE NOT NULL,
  `batch_id` STRING NOT NULL,
  `page_number` INT NOT NULL,
  `entry_position` INT NOT NULL,
  `search_mode` STRING NOT NULL
) USING DELTA;

-- One distinct raw Coverage payload for a source identity and version.
-- Logical key (bronze_key)
CREATE TABLE `bronze_coverage` (
  `bronze_key` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `resource_type` STRING NOT NULL,
  `resource_id` STRING,
  `source_version` STRING,
  `source_updated_at` TIMESTAMP,
  `raw_json` STRING NOT NULL,
  `raw_sha256` STRING NOT NULL,
  `extraction_timestamp` TIMESTAMP NOT NULL,
  `ingestion_date` DATE NOT NULL,
  `batch_id` STRING NOT NULL,
  `page_number` INT NOT NULL,
  `entry_position` INT NOT NULL,
  `search_mode` STRING NOT NULL
) USING DELTA;

-- One distinct raw Encounter payload for a source identity and version.
-- Logical key (bronze_key)
CREATE TABLE `bronze_encounter` (
  `bronze_key` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `resource_type` STRING NOT NULL,
  `resource_id` STRING,
  `source_version` STRING,
  `source_updated_at` TIMESTAMP,
  `raw_json` STRING NOT NULL,
  `raw_sha256` STRING NOT NULL,
  `extraction_timestamp` TIMESTAMP NOT NULL,
  `ingestion_date` DATE NOT NULL,
  `batch_id` STRING NOT NULL,
  `page_number` INT NOT NULL,
  `entry_position` INT NOT NULL,
  `search_mode` STRING NOT NULL
) USING DELTA;

-- One current Patient in the release.
-- Logical key (snapshot_id, patient_key)
CREATE TABLE `silver_patient` (
  `snapshot_id` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `bronze_key` STRING NOT NULL,
  `resource_id` STRING NOT NULL,
  `patient_key` STRING NOT NULL,
  `active` BOOLEAN
) USING DELTA;

-- One current Claim submission. Only used for reconciliation.
-- Logical key (snapshot_id, request_key)
CREATE TABLE `silver_claim_request` (
  `snapshot_id` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `bronze_key` STRING NOT NULL,
  `resource_id` STRING NOT NULL,
  `request_key` STRING NOT NULL,
  `patient_key` STRING,
  `patient_link` STRING NOT NULL,
  `provider_ref` STRING,
  `status` STRING,
  `use_code` STRING,
  `created_at` TIMESTAMP,
  `submitted_value` DECIMAL(34,16),
  `currency` STRING
) USING DELTA;

-- One accepted, current claim-use EOB, including headers without items.
-- Logical key (snapshot_id, eob_key)
CREATE TABLE `silver_claim` (
  `snapshot_id` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `bronze_key` STRING NOT NULL,
  `resource_id` STRING NOT NULL,
  `eob_key` STRING NOT NULL,
  `request_key` STRING,
  `request_link` STRING NOT NULL,
  `patient_key` STRING,
  `patient_link` STRING NOT NULL,
  `provider_type` STRING,
  `provider_ref` STRING,
  `provider_link` STRING NOT NULL,
  `insurer_ref` STRING,
  `insurer_link` STRING NOT NULL,
  `status` STRING NOT NULL,
  `outcome` STRING NOT NULL,
  `use_code` STRING NOT NULL,
  `claim_type` STRING NOT NULL,
  `type_codings` ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>> NOT NULL,
  `created_text` STRING NOT NULL,
  `created_at` TIMESTAMP,
  `billable_start` DATE,
  `billable_end` DATE,
  `billing_month` STRING NOT NULL,
  `payment_date` DATE,
  `identifier_group` STRING,
  `item_count` INT NOT NULL,
  `financial_scope` BOOLEAN NOT NULL
) USING DELTA;

-- One accepted top-level EOB item, independent of its number of codings or amounts.
-- Logical key (snapshot_id, eob_key, line_sequence)
CREATE TABLE `silver_claim_line` (
  `snapshot_id` STRING NOT NULL,
  `eob_key` STRING NOT NULL,
  `line_sequence` INT NOT NULL,
  `product_codings` ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>>,
  `category_codings` ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>>,
  `service_group` STRING NOT NULL,
  `mapping_state` STRING NOT NULL,
  `service_start` DATE,
  `service_end` DATE,
  `service_month` STRING NOT NULL,
  `quantity` DECIMAL(34,16),
  `net_value` DECIMAL(34,16),
  `net_currency` STRING
) USING DELTA;

-- One current standalone Coverage or one fragment in its owning EOB.
-- Logical key (snapshot_id, coverage_key)
CREATE TABLE `silver_coverage` (
  `snapshot_id` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `bronze_key` STRING NOT NULL,
  `resource_id` STRING NOT NULL,
  `coverage_key` STRING NOT NULL,
  `owner_eob_key` STRING,
  `origin` STRING NOT NULL,
  `patient_key` STRING,
  `beneficiary_link` STRING NOT NULL,
  `status` STRING NOT NULL,
  `coverage_type` ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>>,
  `payor_refs` ARRAY<STRING>,
  `period_start` DATE,
  `period_end` DATE
) USING DELTA;

-- One EOB insurance entry, even with no resolved target.
-- Logical key (snapshot_id, eob_key, insurance_pos)
CREATE TABLE `silver_claim_coverage` (
  `snapshot_id` STRING NOT NULL,
  `eob_key` STRING NOT NULL,
  `insurance_pos` INT NOT NULL,
  `focal` BOOLEAN,
  `coverage_key` STRING,
  `link_state` STRING NOT NULL
) USING DELTA;

-- One current Encounter. Patient linkage uses subject.
-- Logical key (snapshot_id, encounter_key)
CREATE TABLE `silver_encounter` (
  `snapshot_id` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `bronze_key` STRING NOT NULL,
  `resource_id` STRING NOT NULL,
  `encounter_key` STRING NOT NULL,
  `patient_key` STRING,
  `subject_link` STRING NOT NULL,
  `status` STRING NOT NULL,
  `class_system` STRING,
  `class_code` STRING,
  `start_ts` TIMESTAMP,
  `end_ts` TIMESTAMP,
  `service_provider_ref` STRING
) USING DELTA;

-- One encounter reference occurrence on an accepted EOB item.
-- Logical key (snapshot_id, eob_key, line_sequence, ref_pos)
CREATE TABLE `silver_line_encounter` (
  `snapshot_id` STRING NOT NULL,
  `eob_key` STRING NOT NULL,
  `line_sequence` INT NOT NULL,
  `ref_pos` INT NOT NULL,
  `encounter_key` STRING,
  `link_state` STRING NOT NULL
) USING DELTA;

-- One EOB monetary or adjudication element, even if it has several codings or no value.
-- Logical key (snapshot_id, eob_key, source_path)
CREATE TABLE `silver_amount` (
  `snapshot_id` STRING NOT NULL,
  `eob_key` STRING NOT NULL,
  `source_path` STRING NOT NULL,
  `amount_scope` STRING NOT NULL,
  `line_sequence` INT,
  `category_codings` ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>>,
  `metric_code` STRING NOT NULL,
  `raw_value` STRING,
  `amount_value` DECIMAL(34,16),
  `currency` STRING,
  `eligibility` STRING NOT NULL
) USING DELTA;

-- One reviewed mapping by release, field role, coding system and code.
-- Logical key (map_version, field_role, code_system, code)
CREATE TABLE `ref_service_category` (
  `map_version` STRING NOT NULL,
  `field_role` STRING NOT NULL,
  `code_system` STRING NOT NULL,
  `code` STRING NOT NULL,
  `service_group` STRING NOT NULL,
  `source_url` STRING NOT NULL,
  `reviewed_on` DATE NOT NULL
) USING DELTA;

-- One source resource extraction window per attempted run.
-- Logical key (batch_id, source_system, resource_type)
CREATE TABLE `ops_batch` (
  `batch_id` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `resource_type` STRING NOT NULL,
  `window_start` TIMESTAMP,
  `window_end` TIMESTAMP NOT NULL,
  `run_kind` STRING NOT NULL,
  `state` STRING NOT NULL,
  `started_at` TIMESTAMP NOT NULL,
  `completed_at` TIMESTAMP,
  `page_count` BIGINT NOT NULL,
  `entries_seen` BIGINT NOT NULL,
  `inserted_rows` BIGINT NOT NULL,
  `replay_rows` BIGINT NOT NULL,
  `rejected_entries` BIGINT NOT NULL,
  `error_code` STRING,
  `distinct_identified_versions` BIGINT NOT NULL,
  `missing_id_entries` BIGINT NOT NULL,
  `repeated_version_entries` BIGINT NOT NULL,
  `reported_total` BIGINT
) USING DELTA;

-- One candidate or published cross-table snapshot.
-- Logical key (snapshot_id)
CREATE TABLE `ops_release` (
  `snapshot_id` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `batch_id` STRING NOT NULL,
  `as_of_utc` TIMESTAMP NOT NULL,
  `map_version` STRING NOT NULL,
  `rules_version` STRING NOT NULL,
  `manifest_json` STRING NOT NULL,
  `state` STRING NOT NULL,
  `published_at` TIMESTAMP,
  `check_failures` INT NOT NULL
) USING DELTA;

-- One rejected entity or entry at its original locator. Reasons are stored together.
-- Logical key (snapshot_id, rejection_key)
CREATE TABLE `dq_quarantine` (
  `snapshot_id` STRING NOT NULL,
  `rejection_key` STRING NOT NULL,
  `batch_id` STRING NOT NULL,
  `source_system` STRING NOT NULL,
  `resource_type` STRING NOT NULL,
  `bronze_key` STRING,
  `entity_path` STRING NOT NULL,
  `reason_codes` ARRAY<STRING> NOT NULL,
  `raw_entry_json` STRING,
  `rejected_at` TIMESTAMP NOT NULL
) USING DELTA;

-- One rule hit for one source entity or child.
-- Logical key (snapshot_id, entity_key, rule_code)
CREATE TABLE `dq_issue` (
  `snapshot_id` STRING NOT NULL,
  `entity_key` STRING NOT NULL,
  `resource_type` STRING NOT NULL,
  `entity_path` STRING NOT NULL,
  `rule_code` STRING NOT NULL,
  `severity` STRING NOT NULL,
  `bronze_key` STRING,
  `disposition` STRING NOT NULL
) USING DELTA;

-- One billing month, EOB status, outcome and claim type.
-- Logical key (snapshot_id, billing_month, status, outcome, claim_type)
CREATE TABLE `gold_claims_summary` (
  `snapshot_id` STRING NOT NULL,
  `billing_month` STRING NOT NULL,
  `status` STRING NOT NULL,
  `outcome` STRING NOT NULL,
  `claim_type` STRING NOT NULL,
  `eob_count` BIGINT NOT NULL,
  `finance_scope_count` BIGINT NOT NULL
) USING DELTA;

-- One billing month, financial metric and currency. Only observed valid amounts.
-- Logical key (snapshot_id, billing_month, metric_code, currency)
CREATE TABLE `gold_monthly_expenditure` (
  `snapshot_id` STRING NOT NULL,
  `billing_month` STRING NOT NULL,
  `metric_code` STRING NOT NULL,
  `currency` STRING NOT NULL,
  `total_value` DECIMAL(38,16) NOT NULL,
  `observed_eobs` BIGINT NOT NULL,
  `zero_eobs` BIGINT NOT NULL,
  `dated_payments` BIGINT NOT NULL
) USING DELTA;

-- One resolved patient in the full snapshot with an active EOB or qualifying Encounter.
-- Logical key (snapshot_id, patient_key)
CREATE TABLE `gold_patient_utilization` (
  `snapshot_id` STRING NOT NULL,
  `patient_key` STRING NOT NULL,
  `active_eobs` BIGINT NOT NULL,
  `encounter_count` BIGINT NOT NULL
) USING DELTA;

-- One billing month and typed provider alias. Unlinked records have explicit buckets.
-- Logical key (snapshot_id, billing_month, provider_type, provider_alias)
CREATE TABLE `gold_provider_analytics` (
  `snapshot_id` STRING NOT NULL,
  `billing_month` STRING NOT NULL,
  `provider_type` STRING NOT NULL,
  `provider_alias` STRING NOT NULL,
  `active_eobs` BIGINT NOT NULL
) USING DELTA;

-- One service month and category, including unmapped. Counts use accepted active lines.
-- Logical key (snapshot_id, service_month, service_group)
CREATE TABLE `gold_service_category` (
  `snapshot_id` STRING NOT NULL,
  `service_month` STRING NOT NULL,
  `service_group` STRING NOT NULL,
  `line_count` BIGINT NOT NULL,
  `distinct_eobs` BIGINT NOT NULL
) USING DELTA;

-- One rule and population per snapshot. Populations can have different units.
-- Logical key (snapshot_id, rule_code, population)
CREATE TABLE `gold_claims_data_quality` (
  `snapshot_id` STRING NOT NULL,
  `rule_code` STRING NOT NULL,
  `population` STRING NOT NULL,
  `affected` BIGINT NOT NULL,
  `denominator` BIGINT NOT NULL,
  `rate` DECIMAL(20,10),
  `severity` STRING NOT NULL
) USING DELTA;
