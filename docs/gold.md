# Phase 5 · Interpreting the metrics

A manager investigating a change in payments should first check the volume of accepted EOBs and the fraction of observations carrying a value. Next, compare like currencies, service mix and the quality page. The results describe two test cohorts independently. They cannot establish a causal relationship or financial savings.

| Output | What is counted | Important limit |
|---|---|---|
| Claims summary | Current, accepted claim-use EOBs by billing month, status, outcome and claim type | One submitted Claim can appear on multiple reports. Active EOB volume is a separate measure. |
| Monthly expenditure | One eligible header amount per EOB, metric and currency for active, complete claims | Billing month describes the start of a period. Unknown dates remain a separate group. The average uses only observed amounts, including zero. |
| Service category | One accepted top-level item per active EOB and sequence | Service month is independent of billing month. Distinct EOB counts inside groups overlap. |
| Providers | Active EOBs by responsible provider reference and billing month | Typed references are grouped under local aliases. The unlinked group remains part of volume. |
| Patient utilization | Active EOB and finished encounter counts per linked patient | Either event admits a patient to the cohort. Encounters from HAPI may be unrelated to the EOB population. The website receives only a distribution. |
| Data quality | Affected count, population, rate and severity for each rule | Different rules overlap. Never sum them to calculate total rejected records. A zero denominator means unavailable. |

## Reading money correctly

- **Submitted** uses a coded HL7 submitted total. A matching Claim.total can independently disagree.
- **Eligible** is a coded adjudication component. **Benefit** is a coded payable benefit. These cannot be combined into one universal adjudicated figure.
- **Reported payment** uses the EOB payment element. Its relationship to individual services, the destination of a payment and a real settlement require additional evidence. A reported amount above the submitted amount is a review flag.
- **Paid to provider**, **paid by patient** and **member liability** use separate explicit CARIN codes. The last figure is unavailable in the profiled HAPI source. The generated dataset exercises that scenario.
- CMS line-specific allowed charge, Medicare provider payment, co-insurance and deductible remain in Silver. No partial service sum substitutes for a missing header amount. No generic insurer-paid KPI is asserted.

Business identifiers can repeat on test data. A duplicate candidate is counted when its entire usable identifier set repeats. The denominator includes only accepted EOBs with usable identifier pairs. Resource version repetitions in a window have a different denominator. Totals do not deduplicate by patient, clinician or dollar amount.

## Verification

[The SQL checks](../design/sql/checks.sql) return mismatches only. The application binds a single candidate ID into all queries. Each current input must be accounted for in Silver. Independent Spark SQL recomputes Gold financial sums and observed, zero and dated counts per metric and currency. Provider volume is reconciled by billing month. Service counts and utilization are checked at their detailed grouping levels. Key, parent, fragment, rate and single-value rules also block promotion. A separate model-driven check resolves all populated parent keys. Missing business evidence remains visible as a data quality observation.

[The mapping file](../config/services.csv) includes a subset of reviewed [CMS type of service codes](https://bluebutton.cms.gov/resources/variables/line_cms_type_srvc_cd/). Match both the coding system and code. Other codes remain explicitly unmapped until reviewed. [FHIR R4 EOB](https://hl7.org/fhir/R4/explanationofbenefit.html) and the [CARIN coding system](https://hl7.org/fhir/us/carin-bb/STU2/CodeSystem-C4BBAdjudication.html) define the underlying structures.
