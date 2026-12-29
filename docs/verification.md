# Version 2 release verification

Local test run on 29 December 2026. Linux, Java 21, Python 3.12, Spark 4.0.1 and Delta 4.0.0. The Windows commands target an existing Ubuntu WSL 2 installation. Native Windows, the WSL bridge, remote GitHub Actions and a production tenant were outside this environment.

| Validation | Outcome |
|---|---|
| Full pipeline | Synthetic baseline inserted 4,493 records. All 15 publication checks passed. The separate Ubuntu launcher ran end to end on Linux using verified cached dependencies. |
| Full replay and update | Replaying inserted zero rows and preserved reported payments at USD 422,511. Revision 2 inserted one EOB version, changing the total to USD 422,512. Reuse preserved that release ID. |
| Earlier data | The version 2 launcher opened the existing revision-1 test release from a separate data copy. Backup verification compared 166 files. The test case also detected a modified copy and refused a busy writer. |
| Update and rollback | Tested a clean original ZIP and a copy with later launcher scripts and Windows line endings. Preview wrote nothing, a repeated apply was empty and rollback reproduced the original file bytes. Edited or unexpected targets and altered archives were rejected. |
| Browser | All seven tabs, both samples, date-pair selection, live release, CSV restrictions and small screens were exercised in Chromium. The ten-step offline guide was checked for unintended network calls. |
| Workload analysis | Synthetic regression MAE 9.16 versus 12.67 for persistence in six rolling comparisons. Sparse public history produced no estimate. The November to December decomposition balanced to the cent. |
| Network boundary | No new public or private payer pull was required. The separate HAPI numbers below are historical. The update requires neither connectivity to the public test server nor a new extraction. |

In an isolated Git index, 67 application tests, 10 design tests and one fresh-release integration test passed. The extraction evidence validator and 25-table contract validator also passed. The workflow configuration is supplied for remote CI and was not executed on GitHub.

## Reproduce the current checks

From a clean Git checkout with dependencies installed, Java 21 available and the verified JARs set up, run the following in Linux or Ubuntu. The last test deliberately fails if the fresh release is missing or falls back to a packaged sample. On a folder without a Git index, the tracked-path test skips. Without Spark enabled, four expression tests skip. Linux backup checks skip on Windows.

```bash
set -e
python validate.py
python design/contract.py
python -m unittest discover -s design/tests
RUN_SPARK_TESTS=1 python -m unittest discover -s tests
export CLAIMS_TEST_LAKE=$(mktemp -d)
python run.py --source demo --data "$CLAIMS_TEST_LAKE"
python -m unittest tests.pipeline_output
```

Spark's local Python test runner may print socket cleanup warnings. Check the actual exit status, pass counts and all release controls. For a safe update see [the upgrade guide](upgrade.md).

# Version 1 evidence retained for comparison

Checked on 23 December 2026 using a local Linux environment, Python 3.12.16, OpenJDK 21, PySpark 4.0.1, Delta Lake 4.0.0 and Chromium 158. These results apply to the isolated test runs. Windows CMD instructions are supplied. Windows, AWS and managed Databricks execution have not been tested.

| Check | Observed result |
|---|---|
| Source and design | 53 saved source checks, 25 table definitions, 13 logical relationships and 10 offline design tests passed. |
| Project suite | 47 tests passed with Spark enabled. The local Spark test runner also emitted socket cleanup warnings. |
| HAPI baseline | 150 pages returned 73,607 records across all five inputs. Accepted 1,918 of 2,133 EOBs, quarantined 215, retained 4,654 lines from accepted headers. |
| HAPI incremental | The later window added 791 EOBs, 791 Claims, 423 Encounters, 163 Patients and zero Coverage rows. There were 2,924 current EOBs and 2,709 accepted, with 7,788 lines. |
| Financial audit | Independent Python Decimal summation of original EOB JSON for accepted, financially eligible records matched Gold in all 544 baseline and 658 updated period, measure and currency groups. This verifies aggregation, not financial validity. |
| Release controls | On HAPI and the synthetic source, 13 SQL queries found no exceptions. Checks of 13 model relationships, root dispositions and line counts passed. |
| Replay and increment | A synthetic baseline inserted 4,493 raw records. Full replay inserted zero. Revision 2 added exactly one EOB version and moved reported payments from USD 422,511 to 422,512. An empty follow-up inserted zero. The approved 1,365 accepted headers remained stable. Reusing committed inputs preserved the updated snapshot ID. |
| Fresh run | A fresh synthetic run produced the same rows in all six serving panels as the bundled synthetic sample. |
| Recovery | The fixture interrupted a scan after completing one resource. Retrying preserved the cutoff and skipped the finished resource. An incomplete export preserved its previous pointer. Tampering with the selected SQLite file blocked API access. |
| User interface | Chromium exercised all six tabs, both sources, definitions, month filters, availability states, CSV and mobile layout at 390 px. Both the standalone file and the FastAPI site passed. A separate browser run verified both refreshed datasets and the disabled CSV control. |

## Why the numbers can change

The packaged HAPI baseline used a 05:22 UTC cutoff. It contains 1,650 eligible recorded payments, of which 57 have a payment date. Before required-field checks the corresponding values were 1,693 and 60. The later live incremental run ended at 16:57 UTC. The offline example stays at the baseline. Public data changes, so a new extraction can produce another valid set of counts.

The 1,918 accepted EOBs are reports of activity. Treat the 880 reported payments above the matched submitted amount as investigation candidates. No business assumption should convert the test data into an insurer's actual expenditure.

## Reproduce

Use the full development environment from [the runbook](runbook.md). In Windows CMD run these commands.

```bat
python validate.py
python design\contract.py
python -m unittest discover -s design\tests -v
set RUN_SPARK_TESTS=1
python -m unittest discover -s tests -v
python run.py --source demo
python run.py --source demo --revision 2
python run.py --source demo --reuse
```

Use a fresh data directory for the two-version demonstration. On Linux use `export RUN_SPARK_TESTS=1`. Omit that variable for the fast suite, which skips four Spark checks. [The model sandbox](../design/sandbox.py) can separately run 13 valid examples and 13 deliberate failures with `python design/sandbox.py --jars runs/jars`.

The reviewed [SQL checks](../design/sql/checks.sql) use a bound snapshot ID. The pipeline supplies views for the release. The following optional queries work in that temporary Spark session.

```sql
SELECT status, sum(eob_count) AS reports
FROM gold_claims_summary GROUP BY status;

SELECT metric_code, currency, sum(observed_eobs) AS observed, sum(total_value) AS amount
FROM gold_monthly_expenditure GROUP BY metric_code, currency;

SELECT resource_type, count(*) AS rejected_roots
FROM dq_quarantine WHERE entity_path='$' GROUP BY resource_type;
```

## Repository handoff

Extract into a new directory. Run `git init -b main`, then `git add --dry-run .` and examine `git status --short`. Keep only the reviewed sample databases. Exclude all new extracts, secrets, private copies, detailed responses, Spark folders and local output. Commit reviewed files and connect to the repository you control. No remote repository or cloud environment was created for this test.
