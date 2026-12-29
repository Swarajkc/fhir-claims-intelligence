**Archived design proposal.** Use the [current runbook](../runbook.md) for execution.

# Payer claims intelligence from FHIR R4

**Phase 2 design for review · 23 December 2026**  
[Architecture report](FHIR_Phase_2_Architecture.pdf) · [Schemas and keys](../../design/dictionary.md) · [Dashboard definitions](../gold.md) · [Presentation notes](../FHIR_Claims_Presenter_Guide.pdf)

## Purpose and evidence

A payer operations team wants to explain changes in claim activity, service mix and reported payments, then locate data defects that could distort those numbers. The primary event in this project is an ExplanationOfBenefit (EOB) with `use=claim`. The input Claim records describe submissions. One submission can be referenced by several EOBs. This is retrospective analytics. It makes no coverage, eligibility, pricing or authorization decisions.

The project uses public test data only. [CMS-9115-F](https://www.cms.gov/newsroom/fact-sheets/interoperability-and-patient-access-fact-sheet) established a secure FHIR Patient Access API for specified payers. Patients can choose apps to access their claims, encounters and other data. [CMS-0057-F](https://www.cms.gov/newsroom/fact-sheets/cms-interoperability-prior-authorization-final-rule-cms-0057-f) extends that framework, including specified non-drug prior authorization information and additional APIs. Key API compliance dates generally start in 2027, depending on the payer. Neither rule provides a public, universal EOB feed or an entitlement to bulk analytics access. This demo models an internal, authorized payer extract. No compliance certification is implied. Prior authorization data is outside the five-resource scope.

The original [Phase 1 investigation](../source-review.md), [aggregate profile](../../evidence/profile.json), [masked R4 shapes](../../evidence/structures.json) and [read-only probe](../../discovery/probe.py) informed this design. The existing 53 evidence checks and 21 unit tests passed again. The sample counts below describe the saved study. The public server changes. Successful downstream loads will have their own counts.

| Observation | Design consequence |
|---|---|
| 2,133 EOB IDs, 2,139 Claims, 1,639 EOB links to 1,638 Claim IDs | Use the EOB as the header. Keep the submitted Claim separately and reconcile only on a verified link. |
| 4,822 items across 2,077 EOBs | Preserve the 56 headers without items. A header total cannot be repeated at line level. |
| 1,568 examples with all links and both USD amounts, covering 54 patient IDs and 142 provider IDs | Accept embedded Coverage. A standalone-only inner join loses the entire linked subset. |
| 215 EOBs missing one or more required header elements | Track rejected records before comparing source counts with accepted rows. |
| 1,124 sub-cent payment values, multiple currencies and 25 discrepancies in 1,578 linked USD comparisons | Keep input text, fixed-point precision and a reconciliation status. Never combine currencies. |
| 60 payment dates for 1,693 payment amounts | Default the chart to billing period, display date completeness and preserve an unknown-month bucket. |

## System boundaries

![Proposed source, lakehouse and local serving path](architecture.png)

**Default local demo.** One manual batch runs Python Requests and local PySpark with Delta Lake. Silver transformations will use Spark SQL files called with `spark.sql()`, supported by PySpark for ingestion boundaries, schemas, reusable functions and checks. Gold materializes six Delta tables. A separate local publishing step copies approved aggregate results into one versioned SQLite file. FastAPI opens it read-only on loopback and serves a small HTML/CSS/JavaScript dashboard. Serving a chart does not require a running Spark session.

**Databricks deployment option.** The same logical model is intended for Databricks Spark and managed Delta tables. Replace local paths with catalog, schema and table names and configure permissions with Unity Catalog. Keep the initial API and website on the laptop. A local publisher with read-only Databricks SQL Connector access pulls just the approved Gold projections from a SQL warehouse, in bounded batches, into the same SQLite format. A laptop cannot directly open a cluster's local file path. A direct Databricks SQL dashboard is a future replacement if the team wants a managed front end. Cluster behavior, permissions, connectivity and costs require separate validation.

### Technology choices

| Component | Responsibility | Why it fits |
|---|---|---|
| HAPI FHIR R4 | Public test endpoint for Patient, ExplanationOfBenefit, Claim, Coverage and Encounter. | Real nested structures, references and coding variation can be explored with no private patient data supplied. |
| Python Requests | Send read-only FHIR searches and follow the returned links sequentially. | The client controls timeouts, throttling and retry rules. Issuing calls from Spark tasks risks duplicate traffic on retries. |
| PySpark | Define explicit R4 types, parse nested arrays and manage Spark job boundaries. | Built-in expressions preserve types and let Spark execute the work. Avoid per-row Python UDFs. |
| Spark SQL | Express joins, version ranking, validations, monetary selection and aggregation in reviewable SQL. | Engineers and analysts can read the same rules. PySpark and `spark.sql()` share one Spark execution engine. |
| Delta Lake | Persist raw versions and queryable tables with transactions and history. | Supports idempotent insert-only MERGE and recoverable per-table writes. Cross-table publication still needs a release check. |
| Databricks and Unity Catalog | Managed Spark, Delta and governance when deployed. | The managed environment can separate raw access from analyst access. Local testing needs neither a paid workspace nor a SQL warehouse. |
| SQLite | Store one small, disposable, read-only copy of publishable Gold projections. | Standard Python support, indexed filters and no database service to install. Delta is authoritative. |
| FastAPI and Uvicorn | Validate filter values and serve typed JSON and local static assets over HTTP. | A single local process separates the UI from storage and exposes an inspectable OpenAPI contract. |
| HTML, CSS, JavaScript and a locally packaged chart library | Render trends, comparisons and quality tables in a browser. | A single page can use the same local origin without separate Node services, external trackers or BI credentials. |
| Git and GitHub | Version contracts, documentation, tests and later transformation code. | Review logic and evidence changes without committing source records, secrets or local data directories. |

The supplied reference image illustrates the medallion layers. Here the source is payer-style FHIR REST search. The observed payload is a search Bundle. A Bulk Data export, EHR credentials, MLflow and machine learning are outside this MVP.

## Bronze contracts and recovery

Each of the five [Bronze schemas](../../design/dictionary.md#bronze_patient) has an identical envelope. Capture the exact UTF-8 JSON text of each `entry.resource` from the response before type coercion or float conversion. `raw_sha256` covers that text. Avoid round-tripping through a dictionary when preserving original bytes. Use protected source storage and keep it out of Git and FastAPI.

1. Request the five resource types separately under one named source. Use `Accept: application/fhir+json` and confirm capability metadata. Read direct matches. The Phase 1 provider includes were for exploration. The five-source MVP groups typed provider references without retrieving a provider directory. A provider identifier remains unverified unless an approved target source is added.
2. For each resource type, start with a full search and follow only the server's own same-origin HTTPS next URLs. Confirm `Bundle.type=searchset`, entry modes, no repeated page links and positive coverage. Compare independent count requests with distinct matches and flag movement during a scan. Stop on unavailable or empty required initial sources. Preserve malformed entries in restricted quarantine. Never turn a partial run into a complete release.
3. Use finite timeouts and bounded backoff for temporary failures and throttling. Honor Retry-After. Log type, batch, page ordinal, status, elapsed time and counts. Exclude URLs with tokens, patient identifiers, raw records, display text and credentials. An expired page restarts the same extraction window.
4. For an identified record, compute `bronze_key` from an unambiguous canonical encoding of source, resource type, logical ID, version or explicit missing marker and raw digest. For a missing ID retain the payload, digest and source locator and quarantine it. Track occurrences separately from distinct payloads. Pre-deduplicate identical observations before insert-only MERGE. A rerun cannot overwrite evidence. A changed payload under the same version is retained and flagged. Compare parsed structures before deciding whether it is a formatting change or a conflict.
5. The capability statement advertises `_lastUpdated`. Verify paired bounds, timestamp precision and filtering in Phase 3. After that test, capture UTC upper bound H before reading and search `ge(previous_success_end - overlap)` and `lt H`. Start with a configurable five-minute overlap in the demo. Use per-type watermarks from successful Bronze windows only. Empty incremental windows are valid after baseline. Unsupported or inconsistent filtering requires bounded full reconciliation.
6. Record `ops_batch` for each type. Advance its cursor only after every page is durably accounted for. A failure replays the uncommitted window. Silver or publication failures reuse committed Bronze. A current-state search cannot prove deletes or recover every intermediate version. Reconcile periodically, flag disappeared IDs and use a confirmed history/deletion feed before retiring records. A mass reset on HAPI blocks publication pending review.

**Accounting.** For a successful extraction, matched entries seen equal newly inserted payloads plus exact replays plus entries rejected before Bronze. Identical retries may be recorded in run diagnostics. A missing-ID record stored in Bronze and later quarantined counts once at each boundary. A batch can be successful while individual records have documented rejections. Never log original JSON in quality messages.

## Silver contracts and transformation plan

Silver and Gold use a shared snapshot ID for one source and one consistent set of Bronze versions, mapping version and rules version. An immutable release manifest pins the contributing versions. Snapshot-specific full recomputation is simple at the measured volume. Reruns reuse the candidate identity for identical inputs and rules, discarding or revalidating incomplete candidate partitions in a controlled future job. Published snapshots stay immutable. A new release removes obsolete line items naturally. No cross-table ACID guarantee is assumed.

For current versions, group by source, resource type and case-sensitive logical ID. Prefer valid `meta.lastUpdated` over fetch time. Version IDs are opaque. Do not sort them numerically or lexically to infer recency. Collapse byte-identical observations first. Where timestamps tie with conflicting content, seek authoritative current state or quarantine the ambiguity. An invalid newest record cannot silently fall back to an older version. A malformed record without a usable time may be retained if it is the only verifiable current observation. Otherwise flag it for reconciliation.

| Contract | Primary FHIR paths and proposed operations |
|---|---|
| `silver_patient` | `id`, `active`. Generate a source-scoped key. Business identifiers may be used in a transient restricted resolution index only. Avoid names and addresses. |
| `silver_claim_request` | Claim `id`, `patient`, `provider`, `status`, `use`, `created`, `total.value/currency`. Keep submission totals for comparison. Claim-only records do not generate EOB headers. |
| `silver_claim` | EOB `id`, `type.coding[]`, `use`, `status`, `outcome`, `identifier[]`, `patient`, `claim`, `provider`, `insurer`, `created`, `billablePeriod`, `payment.date`. One header before expanding items. Derive item count, period month and financial scope. |
| `silver_claim_line` | EOB `item[].sequence`, `productOrService.coding[]`, `category.coding[]`, `quantity.value`, `net`, `servicedDate` or `servicedPeriod`. Use a separate expansion with positive, unique sequences. Keep both coding arrays. |
| `silver_coverage` | Standalone Coverage or EOB `contained[]` with resourceType Coverage. Read `beneficiary`, `payor[]`, `type`, `status`, `period`. For embedded records, the parent EOB supplies the Bronze key. |
| `silver_claim_coverage` | One entry per `insurance[]` position with `focal` and `coverage`. An unresolved target keeps the position and link status. Validate exactly one focal coverage. |
| `silver_encounter` | Encounter `id`, `subject`, `status`, `class.system/code`, `period`, `serviceProvider`. Only a patient subject contributes to patient utilization. |
| `silver_line_encounter` | One row per `item[].encounter[]` reference position. Multiple lines may reference the same encounter. |
| `silver_amount` | Distinct branches for `total[]`, `adjudication[]`, `payment.amount` and `item[].adjudication[]`. Use indexed paths with zero-based array offsets. Preserve all category codings in one row. Store the coded level, original numeric text, parsed amount, currency and eligibility. |

These columns are model choices. Derived keys, flags and quality codes are internal fields. The [masked samples](../../evidence/structures.json) illustrate source shapes. A lookup exposes only methods for observed R4 paths. Additional details, subdetails, added items and extensions stay in Bronze with an unsupported-shape alert until reviewed. Counting a nested detail and its parent together would inflate services.

### Relationships and reference resolution

All joins include snapshot ID. Entity keys include source namespace, resource type and logical ID. A direct Patient reference can occur on many headers. A Claim can be referenced by zero or many EOBs. A header can have zero to many lines and amounts. Insurance entries bridge headers and coverages. Line references bridge items and encounters. Amounts at line scope must link to a valid sequence. All direct foreign keys are recorded in the [dictionary](../../design/dictionary.md). The primary and foreign keys are logical checks. Delta does not automatically enforce uniqueness or resolve relationships.

- Parse relative or same-base absolute references by path. Accept only the expected target type. Preserve case and source scope. For a versioned reference verify the referenced version before linking. Leave foreign URLs and unresolved URNs unlinked. Never fetch arbitrary reference URLs.
- Resolve `#fragment` against the owning EOB's contained array. A suitable key is the source-scoped EOB key plus resource type and fragment ID. Two EOBs can each own a `#cov`. Neither fragment is a global Coverage ID.
- Match logical identifiers only with an unambiguous, approved system/value mapping. Otherwise retain an explicit state such as IDENTIFIER_ONLY, AMBIGUOUS, DISPLAY_ONLY, MISSING, NOT_LOADED or WRONG_TYPE. A display label never becomes a join key.
- Link Claim, Coverage and Encounter only when patient agreement can be established. Flag mismatches. Exclude unsafe associations from related metrics while preserving eligible independent headers. Use the responsible provider in EOB.provider. Keep Practitioner, PractitionerRole and Organization distinct. A reference by itself provides no proof of directory membership.
- A date-only value keeps its source calendar day. Convert offset-bearing instants to UTC for event ordering. Do not shift service or billing dates across months by incidental timezone conversion. Retain partial source precision and use UNKNOWN for periods without a recoverable month. No invented day or midnight is required.

### Proposed code ownership for later phases

| Future module | Work assigned |
|---|---|
| `bronze/client.py` and `bronze/run.py` | HTTP, exact JSON capture, metadata, run accounting, retry and deduplicated Delta writes. |
| `silver/parse.py` | Explicit resource schemas, `from_json`, built-in array operations, isolated parse errors and typed staging views. |
| `silver/sql/current.sql`, `references.sql`, `headers.sql` | Select one current version, resolve FHIR references, separate submission and EOB grains. |
| `silver/sql/lines.sql`, `amounts.sql`, `quality.sql` | Independent array expansion, code/precision rules, rejection reasons and quality evidence. |
| `gold/sql/` | One SQL file per approved output. Reconcile counts and sums before release. |
| `publish/`, `api/`, `web/` | Export the approved snapshot, validate requests and provide the dashboard. |

Python will read versioned SQL files and run them through `spark.sql()` against explicit input views. Use bound values for data and a fixed registry for object names. Schema, source, rules and paths belong in configuration. The current code contains the model and validation queries only.

## Quality, release and recovery

| Check | Proposed consequence |
|---|---|
| Missing primary ID, impossible resource shape or ambiguous current version | Preserve original, quarantine the entity with all reasons and block unsafe joins. |
| Missing required EOB header | Check status, type, use, patient, created, insurer, provider, outcome and insurance. Quarantine missing required objects. A valid identifier-only reference remains distinguishable from an absent object. |
| Duplicate or missing item sequence, missing required service object | Quarantine affected items including their dependent elements. Keep a valid header. Alert on broken parentage. |
| Unmapped service code, absent reference target or partial optional date | Retain eligible record and publish a quality count. A conflicting date range invalidates the affected time assignment. |
| Invalid monetary text, out-of-range precision, missing currency, negative adjustment without policy, ambiguous category | Record a reason and exclude that amount from additive metrics. Never coerce to zero. Preserve valid unrelated amounts. |
| Same resource ID across different versions | Normal history. Within-version conflicts require review. Repeated EOB business identifiers are candidates for investigation, never automatic duplicate deletion. |
| Missing pages, count imbalance, orphaned accepted rows, duplicated keys, mixed snapshots or cross-layer sum errors | Block the candidate release. Continue serving the last verified snapshot. |

For every current source identity, record one disposition among accepted, rejected and explicitly out of scope. Reconcile historical observations, replay observations and unidentifiable rejections separately. For items, original item count on accepted headers equals accepted lines plus quarantined item occurrences. Dependent amount rejects have their own denominator. Multiple rule hits do not create multiple rejected entities. The quarantine record contains a Bronze pointer or, for pre-Bronze failures, the restricted original entry. The issue table records one hit per entity and rule.

At publication, compare header counts, distinct EOB groups, patient/encounter counts, service lines and exact currency-specific sums. Reconcile an amount to Claim.total only for the matching patient, comparable currency and a unique coded submission. Compare line sums only when every relevant item has one eligible submission. A business discrepancy triggers investigation. A change in numbers caused by pipeline aggregation blocks publication.

The dashboard must never read six independently selected latest table versions. Write a candidate manifest with each table version, input lineage, mapping versions, row counts and checks. Publish a single pointer only after all checks pass. Prepare the local SQLite artifact under a unique versioned filename, validate it, and atomically replace a small current-manifest file on the same volume. Each request pins the manifest. Retain the previous file while earlier readers finish. On export failure keep the old version and expose its timestamp. This pattern also avoids replacing an open database file on Windows.

**Decision requested before Phase 3.** Review the EOB counting unit, the billable-period month, retention of embedded coverage and the local aggregate serving boundary. No production ingestion, table migration, transformation, service or deployment is included here.

## Audit details for the review queries

The source run uses one `batch_id` across all five resource windows. A restart can reuse a successfully committed window and retry unfinished types under that ID. Publish only when all five are COMPLETE. `ops_batch.entries_seen` excludes HTTP retransmission of the same page and includes target observations rejected before Bronze. It has two independent partitions.

- Storage accounting uses inserted rows, exact replay rows and pre-Bronze rejects.
- Source identity accounting uses distinct identified versions, extra occurrences of those versions and entries lacking an ID. A pre-Bronze reject with an ID still belongs to the appropriate identity group. For missing version tokens, use the recorded payload digest as the version discriminator. The full-window `reported_total` is an observation, subject to source churn.

The read-only `current_eob_disposition` check uses `review_current_eob(snapshot_id, bronze_key)`, a temporary projection of the manifest's selected source versions before required-field validation. Each key must occur exactly once among accepted headers, root quarantine records and explicit OUT_OF_SCOPE_USE dispositions. This query excludes item-level quarantines and pre-Bronze failures. The Phase 2 harness supplies invented projections. Future production code must supply the projection independently from source versions. Raw append-only history must never be compared directly with current Silver row counts.

A profile check validates the candidate input independently. In particular, reconcile count and identity partitions before release, and block a zero baseline, an unexplained source reset or an unresolved difference from a stable search count. SQL structural checks complement these checks. A passing example is not evidence that real FHIR loads will be complete.

## Technical references

- [FHIR search and paging](https://hl7.org/fhir/R4/search.html), [reference rules](https://hl7.org/fhir/R4/references.html), [Claim](https://hl7.org/fhir/R4/claim.html) and [ExplanationOfBenefit definitions](https://hl7.org/fhir/R4/explanationofbenefit-definitions.html).
- [CARIN adjudication categories](https://hl7.org/fhir/us/carin-bb/STU2/CodeSystem-C4BBAdjudication.html), [CMS provider payment](https://bluebutton.cms.gov/resources/variables/line_prvdr_pmt_amt/) and [CMS allowed charge](https://bluebutton.cms.gov/resources/variables/line_alowd_chrg_amt/).
- [Databricks medallion architecture](https://docs.databricks.com/aws/en/lakehouse/medallion), [Unity Catalog](https://docs.databricks.com/aws/en/data-governance/unity-catalog/) and [SQL Connector for Python](https://docs.databricks.com/aws/en/dev-tools/python-sql-connector).
- [Spark SQL parameters](https://spark.apache.org/docs/4.0.1/api/python/reference/pyspark.sql/api/pyspark.sql.SparkSession.sql.html), [Delta compatibility](https://docs.delta.io/releases/) and [Delta merge](https://docs.delta.io/delta-update/).
- [SQLite URI modes](https://www.sqlite.org/uri.html), [FastAPI static files](https://fastapi.tiangolo.com/tutorial/static-files/) and [Uvicorn with FastAPI](https://fastapi.tiangolo.com/deployment/manually/).
