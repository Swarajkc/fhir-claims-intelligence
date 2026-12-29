# Update an existing project without replacing its data

Use the published pair `FHIR_Claims_Intelligence_v2.0.0.zip` and `update_project.py`. Save both with their original names in Windows Downloads. The updater requires Python 3.11–3.13 and uses only the standard library. No administrator rights or virtual environment activation are required. Keep both files until you have verified the result.

## 1. Protect your working release

Stop any batch and dashboard with Ctrl+C first. Stop editing files while updating. Confirm you are using the same Windows account, Ubuntu distribution and Linux user as before. In Windows CMD, from your existing project folder, record the current release ID.

```cmd
dir run.py
wsl -d Ubuntu -- bash -c "whoami && cat ~/FHIRClaimsWSL/data/demo/serving/current.json"
```

If no pointer appears, check the account and path. A missing pointer does not prove the data is gone. Do not create a fresh batch to fix a path problem.

**For a verified data backup before any code replacement**, extract the ZIP to a separate empty folder such as `C:\FHIR-v2`. Keep the original ZIP in Downloads. In the same CMD window run the following, adjusting the new path if necessary.

```cmd
pushd C:\FHIR-v2\fhir-claims-intelligence
wsl -d Ubuntu -- bash ./run_ubuntu.sh --backup
popd
```

Wait for `PASS  Verified` and keep the backup ID. This is a separate copy on the same Linux disk, so it cannot protect against disk failure. Use an approved encrypted independent backup for that risk. The command does not back up a different account, an old Windows data tree, project edits or credentials. Preserve those independently if needed.

## 2. Preview in the original project

```cmd
python -I "%USERPROFILE%\Downloads\update_project.py"
```

The default is read-only. The script expects the matching ZIP beside it. With a renamed download, pass `--zip "C:\path\release.zip"`. Use `--target "C:\path\old project"` if the current folder does not contain `run.py`. The `-I` flag isolates Python from paths in your project.

The updater validates archive names, lengths and file hashes before comparing the original release and three known troubleshooting helpers. It accepts ordinary Windows line endings. It ignores unrelated files and unchanged release paths. Unrecognized edits, conflicting new paths and missing tracked replacements stop the entire plan. Compare the listed paths with a separate extraction and merge your edits deliberately. There is no force option. A matching digest checks content against the trusted script. Obtain both from a verified source.

## 3. Apply once and check the same release

```cmd
python -I "%USERPROFILE%\Downloads\update_project.py" --apply
wsl -d Ubuntu -- bash ./run_ubuntu.sh --status
wsl -d Ubuntu -- bash ./run_ubuntu.sh --serve-only
```

The code backup is under `%USERPROFILE%\.fhir-claims-updates\<ID>`. Save the printed ID. Check [localhost:8000](http://localhost:8000) for **Synthetic demo**, **Local run**, the previous release ID and the **Operations** tab. Refresh with Ctrl+F5 if necessary. The status command also reports pending work. No ETL rerun is needed. Repeat the preview to confirm no changes remain.

**Protected locations** include raw and Delta data, snapshots, SQLite releases, samples, staged batches, JARs, Git internals, secrets and virtual environments. The updater never runs project code, calls WSL, changes a database or installs dependencies. For an untouched version 1 tree the new release also retires two old phase READMEs, a duplicate Spark dependency file and two obsolete dashboard notes. They are removed only if their old contents match and are included in the code backup. The old source and architecture PDFs remain.

## 4. Undo a code update

Run the downloaded script again from the same original project. Replace `CODE_ID` with the **code** rollback ID. The Linux data backup ID is different.

```cmd
python -I "%USERPROFILE%\Downloads\update_project.py" --rollback CODE_ID
python -I "%USERPROFILE%\Downloads\update_project.py" --rollback CODE_ID --apply
```

Files are replaced atomically one at a time. An ordinary write failure triggers reversal of completed writes. After a power loss use the printed rollback ID to inspect and restore the interrupted plan. Rollback refuses to overwrite post-update edits. It restores previous file contents and removes only unchanged new files it added. Empty directories can remain. File timestamps and platform-specific ACLs are outside this backup. Keep copies private.

## Git handoff

Use a **clean, separate extraction** of the project root for the first GitHub push. This avoids carrying unknown local files or old Git history onto a remote. The updater is release-specific and should stay unchanged. No remote has been configured by this package.

```cmd
git init -b main
git add --dry-run .
git add .
git diff --cached --name-status
git status --short
```

Inspect before committing. Only the two packaged sample SQLite files, their pointers and approved test artifacts belong in Git. Review PDFs, JSON and HTML too. Run an approved secret and sensitive-data scanner before any push. Git ignore rules cannot protect content that is already tracked. Use a private repository, required CI, protected branches, mandatory review and secret scanning. Give analysts read access to approved aggregates only. Never give reviewers Git access as a way to share patient data.

The CI workflow runs offline source, model, API, updater and Spark checks, then builds a fresh synthetic release. It needs outbound access for dependencies. It has read-only repository permissions, no deployment credentials and no live HAPI step. Review and lock all transitive dependencies, sign release artifacts, verify provenance and scan the build in your own pipeline before promotion.
