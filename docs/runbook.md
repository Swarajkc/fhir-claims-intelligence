# Run the project

## Which copy am I using?

| Command or file | Data location | What runs |
|---|---|---|
| `dashboard.html` or `docs/FHIR_Payer_Walkthrough.html` | Two embedded historical test summaries | Browser only |
| `python serve.py` in Windows | `<project>\data` with a per-source fallback to approved examples | Uvicorn and FastAPI only |
| The older Windows `python start_demo.py` | Usually `C:\FHIRClaimsDemo\demo` | Windows Spark, separate from Ubuntu |
| `wsl -d Ubuntu -- bash ./run_ubuntu.sh --serve-only` | `~/FHIRClaimsWSL/data/demo/serving` | Verify the existing synthetic release and serve it |
| `wsl -d Ubuntu -- bash ./run_ubuntu.sh` | `~/FHIRClaimsWSL/data/demo` | Generate synthetic FHIR, run Spark, check, publish and serve |
| `wsl -d Ubuntu -- bash ./run_ubuntu.sh --hapi` | `~/FHIRClaimsWSL/data/hapi` | Public HAPI R4 test refresh only, separate from demo |

`~` means the active Ubuntu user’s home. For the account named `ubuntu` this is normally `/home/ubuntu`. Use `wsl -d Ubuntu -- bash -c "echo ~"` to confirm. A Windows Explorer location for this example is `\\wsl.localhost\Ubuntu\home\ubuntu\FHIRClaimsWSL\data\demo`. Inspect in read-only mode. Never move individual Delta files or copy just their Parquet files without the transaction logs.

**Why Ubuntu?** This Windows installation could find winutils but Spark’s Hadoop component failed at NativeIO Windows access0. WSL 2 runs Java, Python and Spark in Linux, avoiding the missing Windows DLL. Ubuntu is a local runtime choice. Running the website alone needs no Spark. Managed Databricks would supply its own runtime.

## First installation from Windows CMD

1. Use a local private directory outside a synchronized folder. Extract the ZIP. Open CMD in the folder containing `run_ubuntu.sh` and `run.py`.
2. Run `wsl -l -v`. With Ubuntu 24.04 already installed, use the commands below. If Ubuntu is absent, follow [Microsoft’s WSL installation guide](https://learn.microsoft.com/windows/wsl/install) and use an ordinary Ubuntu account.
3. Install prerequisites once if missing. Enter the Ubuntu password only in the local terminal. Use a regular user for the project.

```cmd
wsl -d Ubuntu -- bash -c "sudo apt-get update && sudo apt-get install openjdk-21-jdk-headless python3.12-venv"
wsl -d Ubuntu -- bash ./run_ubuntu.sh --check
wsl -d Ubuntu -- bash ./run_ubuntu.sh
```

The launcher creates a private Python environment under `~/FHIRClaimsWSL/.venv`. The first setup may download several hundred MB. It copies the approved source files into a short-lived Ubuntu directory. It checks the two Delta library digests and reuses local JARs when present. A clean install caches them under `~/FHIRClaimsWSL/jars`. `--check` prepares prerequisites without running the batch. The temporary app copy is removed on normal exit. The data directory persists.

Look for PASS messages for Bronze, Silver, Gold and Published. Open [the local dashboard](http://localhost:8000). The default is **Synthetic demo**. **Local run** means the website verified a saved publication. **Sample** means a fixed example. **Checks passed** means the controls reconciled. Source defects are still reported. To refresh without starting the website use `--no-serve`. To restart the website with the existing release use `--serve-only`. Stop with Ctrl+C.

## Inspect and protect the data

```cmd
wsl -d Ubuntu -- bash ./run_ubuntu.sh --status
wsl -d Ubuntu -- bash ./run_ubuntu.sh --backup
wsl -d Ubuntu -- bash ./run_ubuntu.sh --verify-backup BACKUP_ID
```

Replace `BACKUP_ID` with the printed data ID. Stop writers before backup. The copy includes both source folders if present. The backup uses local disk space roughly equal to the data size. It holds available writer locks, checks every file, checks source stability, verifies published summaries and stores an integrity manifest. It refuses links or an invalid selected publication. Keep backup copies protected. Checksums do not substitute for independent access controls.

| Path below `~/FHIRClaimsWSL/data/demo/` | What it means |
|---|---|
| `pending.json` and `spool/<batch>/` | In-progress extraction and recovery evidence. Completed staging files can be removed once raw JSON is in Bronze. |
| `bronze/bronze_eob/` and four sibling resource tables | Original JSON with history, version, timestamp, batch and key. `ops_batch` records batch counts. |
| `bronze.json` | Committed input versions and extraction cutoff |
| `snapshots/<release>/silver_*` | Linked records, services and financial facts |
| `snapshots/<release>/dq_issue` and `dq_quarantine` | Rule violations and rejected entities |
| `snapshots/<release>/gold_*` | Six analytical Delta tables. Patient-level Gold stays restricted. |
| `serving/current.json` and `serving/<release>.sqlite` | Validated release pointer, digest and the summary file read by the website |

**Recovery rehearsal**. Verify the backup first. Inside Ubuntu, from the project root, substitute the backup ID and run the following to examine a recovered copy. The commands create a fresh recovery folder. They never replace the current data.

```bash
set -e
base="$HOME/FHIRClaimsWSL"
id="BACKUP_ID"
bash ./run_ubuntu.sh --verify-backup "$id"
recovery=$(mktemp -d "$base/recovery.XXXXXXXX")
cp -a "$base/backups/$id/data" "$recovery/data"
"$base/.venv/bin/python" serve.py --data "$recovery/data" --port 8081
```

Compare release IDs at [localhost:8081](http://localhost:8081). Stop with Ctrl+C. Use explicit `--data` on subsequent manual commands for that recovery folder. The normal launcher always uses the original location. Preserve failed candidates for investigation.

## Optional developer and live test commands

To exercise an increment safely, use a **new** scratch directory in Ubuntu after the first successful setup. Open Ubuntu with `wsl -d Ubuntu` from the project folder. Each invocation below runs in the same Linux shell.

```bash
set -e
base="$HOME/FHIRClaimsWSL"
py="$base/.venv/bin/python"
scratch=$(mktemp -d "$base/test.XXXXXXXX")
"$py" run.py --data "$scratch" --jars "$base/jars" --source demo
"$py" run.py --data "$scratch" --jars "$base/jars" --source demo --mode full
"$py" run.py --data "$scratch" --jars "$base/jars" --source demo --revision 2
"$py" run.py --data "$scratch" --jars "$base/jars" --source demo --reuse
```

Baseline yields 1,284 active EOBs and USD 422,511. Identical replay inserts zero. Revision 2 changes one EOB, giving USD 422,512. Reuse keeps the same release. Use `--through bronze`, `--through silver` or `--through gold` to stop at a specific stage. Use `--reuse` to rebuild from committed Bronze. Direct `run.py` calls on an existing revision 2 directory must specify revision 2 again when extracting.

For a public API exercise, `check_hapi.py` tests only metadata. `explore.py` and `validate.py` reproduce the discovery checks. The Ubuntu `--hapi` option explicitly requests all five public test endpoints through `run.py`. Run it only if the test service is available and approved for the exercise. Resume the normal demo website after the first synthetic run and choose **HAPI R4 test data**. Confirm **Local run** rather than relying on the sample. A timeout cannot invalidate an existing demo. Never send patient data to HAPI.

## Troubleshooting

| Symptom | Action |
|---|---|
| No local release | Check the Ubuntu account and `--status`. Check the distinction between `python serve.py` and the WSL command. |
| API unavailable | Stop live refresh. Keep the previous release. Never bypass TLS, page validation or reconciliation. |
| Interrupted batch | Resume the same source and revision. Check for pending work and avoid concurrent writers. |
| HTTP 503 or file-integrity error | Preserve evidence. Check the verified backup in a new folder. Avoid regenerating a checksum to hide a mismatch. |
| Port in use | Stop the previous server. Alternatively run the Ubuntu Python executable against `serve.py --data ~/FHIRClaimsWSL/data --port 8081`. |
| Missing Python setup or JAR | Run `--check` once from a trusted network, then retry. Avoid unsigned DLL or helper downloads. |

[Update and rollback](upgrade.md) · [Stage contracts](../design/dictionary.md) · [Bronze](bronze.md) · [Silver](silver.md) · [Gold](gold.md) · [Operations analytics](operations.md) · [Validation](verification.md)
