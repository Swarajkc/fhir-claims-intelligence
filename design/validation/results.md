# Validation record

**23 December 2026 · Phase 2 model review · local execution**

The saved Phase 1 observation was reused. The Spark tests used synthetic values, no remote endpoint and no existing database. Run instructions and dependencies are in the [root guide](../../README.md).

| Check | Result |
|---|---|
| Saved evidence | 53 of 53 SQLite and structural checks passed |
| Phase 1 offline suite | 21 passed |
| Phase 2 offline suite | 10 passed, including checks against unsafe Gold exports and incomplete parent keys |
| Model | 25 tables, 270 field definitions, 13 key relationships, matching Markdown and DDL |
| Temporary Delta definitions | 25 of 25 created, with the expected column names, order, types and transaction logs |
| Spark SQL examples | 13 of 13 valid examples returned no violations. Each of 13 faulty examples returned a violation. |
| Cleanup | Spark stopped and temporary storage was removed |

**Environment** · Debian Linux, Python 3.12.16, OpenJDK 21, PySpark 4.0.1, Delta Lake 4.0.0, Scala 2.13 artifacts. The local sandbox used the two JARs described in the README via `--jars`. PySpark used two local threads, UTC and an in-memory catalog.

## Errors detected

The [queries](../sql/checks.sql) are read-only comparisons. [Synthetic examples](../scenarios.py) supply only the typed columns the checks need. A valid query result is an empty set. Each test changes one projected input, checks for at least one exception and restores the original example.

| SQL check | Fault introduced and detected |
|---|---|
| `bronze_window` | An EOB observation disappeared from the inserted plus replayed plus rejected count. |
| `current_eob_disposition` | A root rejection was attributed to an already accepted EOB, leaving another current record without a disposition. |
| `header_keys` | Two headers had the same EOB key in one snapshot. |
| `line_keys` | An EOB had two lines with sequence 1. |
| `line_parents` | A line referenced an absent EOB. |
| `coverage_owner` | An insurance entry used a fragment from another EOB. |
| `one_header_amount` | A line submission was also counted as a header submission. |
| `header_summary` | A monthly status group lost an EOB. |
| `money_by_month` | A reported aggregate of USD 70.125 was doubled to USD 140.25. |
| `service_lines` | A service group gained a duplicate line. |
| `provider_volume` | The unknown-provider bucket lost an active EOB. The test checks monthly totals and cannot identify every misassignment between providers. |
| `patient_utilization` | An extra visit was counted for a patient. |
| `quality_fractions` | A zero-denominator rate was reported as zero instead of unavailable. |

## Limits

The model checker validates proposed relationships. Observed FHIR records have not been loaded into these tables. The synthetic SQL tests do not exercise a source parser, live pagination in a Bronze job, actual money classification, restart behavior or dashboard requests. This run does not establish Windows, automatic JVM dependency resolution or Databricks compatibility. The model still needs business review before implementation.
