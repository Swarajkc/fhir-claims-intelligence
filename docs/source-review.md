**Archived discovery results.** Later verification is recorded in [the validation report](verification.md).

# Can HAPI R4 support a claims analytics demo?

**Phase 1 source review • 23 December 2026 • 10:01:30 to 10:02:21 Nepal time (04:16:30 to 04:17:21 UTC)**

**Yes, for an educational demonstration of resource volume, service lines, reference quality, reported payments and reconciliation.** A complete monthly payment series and a total member responsibility metric are unsupported. Stop at source review. Agree on the meaning of a claim, the time basis for expenditure, the treatment of embedded coverage and the coverage of each amount before moving to architecture.

## 1. What was tested

The objective was to test five live endpoints and measure the overlap among fields needed for analytics. No project files or prior FHIR dataset were present in the working directory. The investigation used public test data and read-only GET requests. No real patient information was supplied. No server records, Git repositories, databases or infrastructure were modified.

The [HAPI capability statement](https://hapi.fhir.org/baseR4/metadata) returned **FHIR 4.0.1** and advertised read, search and `_lastUpdated` on all five types. Every direct match inspected had `id`, `meta.versionId` and `meta.lastUpdated`. Incremental correctness, deletion handling and replay remain untested.

| Resource | Count / search HTTP | Reported matches | Retrieved matches | Pages | Scope |
|---|---|---:|---:|---:|---|
| [Patient](https://hapi.fhir.org/baseR4/Patient?_summary=count&_total=accurate) | 200 / 200 | 45,359 | 100 | 1 | First page |
| [ExplanationOfBenefit](https://hapi.fhir.org/baseR4/ExplanationOfBenefit?_summary=count&_total=accurate) | 200 / 200 | 2,133 | 2,133 | 22 | Exhausted |
| [Claim](https://hapi.fhir.org/baseR4/Claim?_summary=count&_total=accurate) | 200 / 200 | 2,139 | 2,139 | 11 | Exhausted |
| [Coverage](https://hapi.fhir.org/baseR4/Coverage?_summary=count&_total=accurate) | 200 / 200 | 1,355 | 1,355 | 7 | Exhausted |
| [Encounter](https://hapi.fhir.org/baseR4/Encounter?_summary=count&_total=accurate) | 200 / 200 | 22,619 | 100 | 1 | First page |

The count links query a changing server. The fixed source for this report is [the recorded profile](../evidence/profile.json). Search totals come from `Bundle.total` with an accurate count request. The direct search used `_count=100` for Patient, EOB and Encounter, and 200 for Claim and Coverage. All searches returned `Bundle.type=searchset`. The probe followed each server-supplied next link to the configured bound. It read **5,827 direct matches** in 42 pages. The two first pages are convenience samples, so their field frequencies cannot describe all patients or encounters.

The EOB search used five repeated `_include` parameters for patient, provider, claim, coverage and encounter. Another **3,726 included entries** helped verify links across all 22 EOB pages. Some occurred on more than one page. Included entries never increase the EOB match count. The inspection compared target type and logical ID across the included set. The public server can change between calls and offers no snapshot guarantee in this workflow.

## 2. What the actual JSON contains

The [eight masked examples](../evidence/structures.json) come from observed resources. Each object preserves reviewed keys, nesting, primitive type tokens and one array member. The five resource examples are supplemented with EOB examples for contained coverage, a logical patient identifier and a missing item array. Unreviewed keys are omitted from examples and counted under `_other` at the profiled level. The profile counts all applicable array members. Raw records stay in process memory for this exploration.

| Path under each matching entry's resource | Observed evidence and relevance |
|---|---|
| `Patient.id`, `identifier[].system/value` | Both present in 100/100. Business identifiers and server IDs are separate. No patient names are required for volume, service or linkage metrics. |
| `ExplanationOfBenefit.status`, `use`, `type.coding[]`, `outcome` | All 2,133 use claim. Status is active on 2,117 and draft on 16. Outcome is complete on 1,921 and absent on 212. Complete means processing completed. It cannot establish approval or payment. |
| `ExplanationOfBenefit.created`, `billablePeriod.start`, `payment.date` | 1,924 creation dates, 1,796 billing period starts and 60 payment dates. Each answers a different time question. |
| `Claim.patient`, `provider`, `insurance[].coverage`, `item[]`, `total` | 2,122 of 2,139 Claims had items. There were 5,002 lines, 2,833 numeric line nets and four lines without sequence. Numeric total on 1,962 Claims, including 1,954 USD, two KES, two SAR and four in the profiler's other bucket. |
| `Coverage.beneficiary`, `payor[]`, `period`, `class[]` | All 1,355 have beneficiary and payor. Beneficiary is a direct Patient reference on 944, identifier based on 410 and contained on one. Period appears on 900 and class on 1,017. Subscriber and beneficiary can differ. |
| `Encounter.subject`, `class`, `status`, `period`, `serviceProvider` | Of 100, 97 link directly to Patient, one has a logical identifier and two lack subject. Period appears on 92 and serviceProvider on seven. Encounter class is a Coding object in R4. |

The following is a shortened structural excerpt from the first EOB example. Type tokens mask all primitive values. The excerpt illustrates one observed shape. Other EOBs use a service period, a different set of categories, or no lines.

```json
{
  "patient": {"reference": "<string>"},
  "provider": {"reference": "<string>"},
  "insurance": [{"coverage": {"reference": "<string>"}}],
  "item": [{
    "sequence": "<number>",
    "servicedDate": "<string>",
    "productOrService": {"coding": [{"system": "<string>", "code": "<string>"}]},
    "adjudication": [{
      "category": {"coding": [{"system": "<string>", "code": "<string>"}]},
      "amount": {"value": "<number>", "currency": "<string>"}
    }]
  }],
  "total": [{
    "category": {"coding": [{"system": "<string>", "code": "<string>"}]},
    "amount": {"value": "<number>", "currency": "<string>"}
  }],
  "payment": {"amount": {"value": "<number>", "currency": "<string>"}, "date": "<string>"}
}
```

## 3. Which links actually work?

| EOB path | Observed reference forms | Verified result |
|---|---|---|
| `patient` | 1,870 direct Patient references and 263 identifier based | All direct links resolve to 290 distinct targets. Direct patient coverage is 87.7%. |
| `provider` | 1,568 Practitioner and 272 Organization references, 263 identifiers, 27 display only, three missing | All 1,840 direct links resolve to 181 distinct targets. Keep resource type with provider ID. PractitionerRole is also possible in R4. |
| `claim` | 1,639 direct links and 494 absent | All links resolve to 1,638 distinct Claims and agree on patient. One Claim appears on two EOBs. |
| `insurance[].coverage` | 1,572 fragments, 86 direct Coverage links, 263 identifiers, two display only | All fragments resolve inside the same EOB and match the beneficiary. Direct links resolve to 27 standalone Coverage IDs with matching beneficiary. 210 EOBs lack insurance. |
| `item[].encounter[]` | 1,671 literal links on 1,614 EOBs | 1,532 distinct Encounter IDs. All resolved subjects matched the EOB patient. Count distinct encounters to avoid repeated-line inflation. |
| `careTeam[].provider`, `insurer` | 1,638 direct care team references. Only 83 direct insurer references, 1,876 display only and 174 absent. | Care team and insurer are separate roles. Neither was included for target resolution. |

An example like `Patient/<id>` uses a server-scoped logical ID. A reference containing only `identifier.system` and `identifier.value` needs a verified match to a business identifier. A value like `#coverage` resolves only inside the owning EOB's `contained[]`. A display label alone is insufficient. The probe also recognizes unversioned absolute references to this base. It leaves external, versioned and URN references separate.

**Overlap test.** A row qualifies for the link check when Patient and provider resolve, Claim and at least one line Encounter agree on the patient, and at least one Coverage has the same beneficiary. Coverage may be standalone or contained. Of all EOBs, 1,568 pass. All 1,568 also have the nine checked header elements, active status, claim use, complete outcome, exactly one HL7-coded USD submitted total and a numeric USD payment. They span **54 patient IDs, 142 provider IDs and 1,568 Claim IDs**. There are 296 zero payments and no payment dates in this subset. These are linked examples, with possible repeated synthetic cases. The test does not verify every line, clinical validity, payer identity or coverage dates.

**Consequence.** Requiring standalone Coverage in that same check yields zero. Preserve embedded coverage in the scope discussion. If five independently stored source resources must all match directly, stop and evaluate a curated synthetic R4 corpus with those explicit links first.

## 4. Can line items and services be analyzed?

Yes. 2,077 EOBs have 4,822 top-level items. Keep 56 EOBs without items visible in header counts. Sequences are positive and unique inside each EOB in this scan. `item[].sequence` repeats across different EOBs.

| Line evidence | Count out of 4,822 | Implication |
|---|---:|---|
| `productOrService.coding[]` with system and code | 4,821 | Three point to a data-absent-reason system. One line has two codings. |
| Recognized service system, excluding absence reasons | 4,818 | Recognition does not validate individual codes or supply a service category. |
| `category` | 4,259 | Use an explicit code map before grouping. Keep an unmapped bucket. |
| `servicedPeriod` or `servicedDate` | 4,259 and 395 | 4,654 lines have a usable day. Leave 168 as undated. |
| `net.value` | 2,698 | A line net is distinct from an insurer payment. |
| `adjudication[]` | 2,927 | 1,610 headers have some line adjudication. Only 450 have it on every line. |

Service codings span SNOMED CT, CVX, NDC, CPT, LOINC, RxNorm, HCPCS and CDT. A claim type such as professional or institutional describes a header. It cannot replace a line service category. Counting exploded adjudication or coding rows as services would inflate utilization.

## 5. What do the amounts mean?

Read the pair `category.coding[].system` and `code` together. Amounts are `Money` objects with separate value and currency. A category count below counts matching entries. Each entry is counted once per distinct recognized category. A single EOB can have multiple categories. No mixed-currency expenditure was computed.

| Question | Source and observation | Supported interpretation |
|---|---|---|
| Submitted charges | `total[].amount` with HL7 `submitted` on 1,631 USD entries and one INR entry. Another 230 USD entries lack the category system. | Report coded submissions by currency. Keep system-free entries separate pending mapping. Claim.total is an independent comparison. |
| Amount considered for adjudication | 52 HL7 `eligible` totals and 2,531 CMS `line_alowd_chrg_amt` line entries. | These are differently defined measures at different levels. No universal adjudicated total is present. |
| Benefit payable | Two HL7 `benefit` totals, plus 21 without a coding system. | A benefit can differ from the payment after adjustments. |
| Payment amount | `payment.amount.value` on 1,693 EOBs, all USD. 305 are zero, 440 EOBs have no numeric payment and 1,124 amounts have fractions of a cent. | Report the EOB payment as recorded. Preserve decimal precision and agree on rounding. Keep absent values distinct from zero. |
| Provider payment | 53 CARIN `paidtoprovider` header entries and 110 line entries. CMS `line_prvdr_pmt_amt` on 2,531 line entries. | The CMS category specifically denotes Medicare payment to provider. Attribute by source definition and never add these values to header payment. |
| Paid by patient | 53 CARIN `paidbypatient` totals and 110 line entries. | This represents amounts already paid. |
| Patient responsibility | No `memberliability` code detected in EOB totals, overall adjudication or top-level line adjudication. CMS coinsurance and Part B deductible each appear on 2,531 line entries. | Show named components independently. Leave full liability unavailable. Do not calculate it from submitted minus paid. |

**Timing.** Only 60 of 1,693 numeric payments have a payment date (3.5%, across 24 months). A payment-date chart would leave 1,633 payments undated. An alternative is **reported payment amount by billing-period start month**, which has both fields for 1,627 EOBs. Keep 66 in an unknown-month group. This measures amounts associated with billing periods, never the date cash moved. Neither EOB creation nor server update time establishes settlement.

### Independent comparisons in USD

| Diagnostic | Comparable pairs | Exactly equal | More than $0.01 apart |
|---|---:|---:|---:|
| HL7 submitted total vs linked Claim.total | 1,578 | 1,553 | 25 |
| HL7 submitted total vs sum of every line's submitted amount | 165 | 162 | 3 |
| EOB payment vs CARIN paid to provider | 52 | 52 | 0 |

Comparisons use decimal numbers, one uniquely identifiable coded amount per side, and USD only. For the line check every item must have one HL7 submitted or CMS submitted-charge entry. No incomplete subtotals or missing-as-zero comparisons enter the check. Exactly one cent is included in the separate within-cent category, which was empty. Investigate discrepancies before making a common metric. The 52 agreements cannot justify substituting one category for another elsewhere.

## 6. Data quality and review decision

- No missing or repeated resource IDs were observed within a direct endpoint scan. Among 1,896 EOBs with usable business identifiers, 1,214 rows were in 308 repeated sets. Each set is the sorted collection of distinct nonempty system/value pairs on one EOB. Investigate repetitions, revisions and test-data reuse before defining a duplicate claim rate.
- 215 EOBs lack at least one of status, type, use, patient, created, insurer, provider, outcome or insurance. One total lacks a category. The presence check is narrower than a conformance validator. The same EOB may have several issues.
- A missing reference object, identifier-only link, display label and unresolved direct reference need separate counts. For example, three provider objects are absent, while 293 EOBs lack a direct provider link. Patient has zero absent objects and 263 without a direct link.
- The profile provides field, linkage and discrepancy counts. It cannot validate a patient population, duplicate claim rate, denial rate, final insurer expenditure, member liability or operational payment timing.

**Proposed scope for review.** Keep HAPI for the educational EOB volume, status, service, provider, patient, encounter, payment-coverage and quality exercises. Use EOB counts as an explicit activity measure and expose any unmatched group. Report averages only within a named amount type and currency using the number of available observations. Hold the full monthly cash-flow and patient-liability metrics.

For an alternative, evaluate [CMS Blue Button synthetic accounts](https://bluebutton.cms.gov/data/understanding-the-data/) for payer-specific financial fields. The [downloadable sample](https://bluebutton.cms.gov/api-documentation/explore-the-api/) covers Patient, Coverage and EOB. Verify the exact date fields and linked resources before relying on it. The [HL7 CARIN pharmacy example](https://www.hl7.org/fhir/us/carin-bb/STU2/ExplanationOfBenefit-EOBPharmacy1.html) provides a targeted member-liability test case. Keep external examples outside the measured HAPI population.

## 7. Reproduction and acceptance

Follow the [run instructions](../README.md). [Validation SQL](../validation.sql) runs locally against the aggregate JSON using a temporary in-memory SQLite connection. The SQL compares page sums and counts, ID accounting, header and item coverage, link resolution counts, overlapping sample sizes and financial comparison partitions. It performs no source or table writes.

The saved run passed **53/53 evidence checks** and **21/21 offline tests**. These tests deliberately permit documented source discrepancies. They check that discrepancies are counted and the comparisons reconcile. Examples of the underlying queries follow. The validator binds `:doc` to the content of the profile.

```sql
SELECT key AS resource,
       value ->> 'reported' AS reported,
       value ->> 'matched' AS inspected,
       value ->> 'distinct_ids' AS distinct_ids,
       value ->> 'more_pages' AS more_pages
FROM json_each(:doc, '$.inventory');

SELECT json_extract(:doc,'$.financial.payment.numeric') AS amount_present,
       json_extract(:doc,'$.financial.payment.with_date') AS also_dated,
       json_extract(:doc,'$.overlap.with_usd_amounts') AS linked_usd,
       json_extract(:doc,'$.overlap.with_payment_date') AS linked_dated;
```

Phase 1 evidence is ready for review. All required searches responded, examples were inspected, full scans reconciled to their reported totals, and limitations were recorded. A source decision is still required. No proposed schema, ingestion, transformation or dashboard has been implemented.

## Reference guide

- [HAPI R4 public test server](https://hapi.fhir.org/) and [R4 metadata](https://hapi.fhir.org/baseR4/metadata) for endpoint capabilities and the test environment.
- HL7 FHIR R4 [search](https://hl7.org/fhir/R4/search.html), [references](https://hl7.org/fhir/R4/references.html), [EOB element definitions](https://hl7.org/fhir/R4/explanationofbenefit-definitions.html) and [Claim element definitions](https://hl7.org/fhir/R4/claim-definitions.html).
- HL7 [adjudication value codes](https://terminology.hl7.org/CodeSystem-adjudication.html) and [CARIN adjudication codes](https://hl7.org/fhir/us/carin-bb/STU2/CodeSystem-C4BBAdjudication.html).
- CMS Blue Button variable definitions for [submitted charges](https://bluebutton.cms.gov/resources/variables/line_sbmtd_chrg_amt/), [allowed charges](https://bluebutton.cms.gov/resources/variables/line_alowd_chrg_amt/), [provider payment](https://bluebutton.cms.gov/resources/variables/line_prvdr_pmt_amt/), [coinsurance](https://bluebutton.cms.gov/resources/variables/line_coinsrnc_amt/) and [Part B deductible](https://bluebutton.cms.gov/resources/variables/line_bene_ptb_ddctbl_amt/).
