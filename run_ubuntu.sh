#!/usr/bin/env bash
# Windows CMD in the project folder: wsl -d Ubuntu -- bash ./run_ubuntu.sh --serve-only
set -euo pipefail
umask 077
stop() { printf 'STOP. %s\n' "$*" >&2; exit 1; }
mode=${1:-run}
case "$mode" in
    run|--check|--no-serve|--serve-only|--status|--backup|--hapi) (( $# <= 1 )) || stop "One mode at a time." ;;
    --verify-backup) (( $# == 2 )) || stop "Use --verify-backup ID" ;;
    *) stop "Options: --check --status --backup --verify-backup ID --no-serve --serve-only --hapi" ;;
esac
[[ $(uname -s) == Linux && $EUID != 0 ]] || stop "Use a regular Ubuntu account, without sudo."
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
base="$HOME/FHIRClaimsWSL"
[[ $base =~ ^/[a-zA-Z0-9._/-]+$ && $base != /mnt/* && ! -L $base ]] || stop "Use a private Linux home without spaces."
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV PYSPARK_PYTHON PYSPARK_DRIVER_PYTHON
unset HADOOP_HOME HADOOP_CONF_DIR SPARK_HOME SPARK_CONF_DIR CLAIMS_LOCAL_DEBUG
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
cd "$src"
for dir in "$base" "$base/.venv" "$base/data" "$base/data/demo" "$base/data/hapi"; do
    [[ ! -L $dir ]] || stop "Linked runtime and data folders are not supported."
done
if [[ -e $base ]]; then
    [[ -O $base && -d $base && $(stat -c %a "$base") == 700 ]] || stop "Check ownership and private mode 700 on $base"
fi
case "$mode" in
    --status|--backup|--verify-backup)
        [[ -d "$base/data" ]] || stop "No data under $base. Check the Ubuntu account."
        exec python3.12 -B -m payer.maintenance "$@" ;;
esac
py="$base/.venv/bin/python"
lake="$base/data"
if [[ $mode == --serve-only ]]; then
    [[ -x $py && -r "$lake/demo/serving/current.json" ]] || stop "No saved demo in this account. Check --status before starting a new run."
else
    command -v java >/dev/null && python3.12 -I -c 'import venv, ensurepip' || stop "Install openjdk-21-jdk-headless and python3.12-venv in Ubuntu."
    mkdir -p -- "$base"
fi
# Only code, offline samples and pinned configuration enter the temporary copy.
# A private Linux path avoids Windows path and JVM library-lock problems.
app=$(mktemp -d -- "$base/app.XXXXXXXX")
trap 'rm -rf -- "$app"' EXIT
cp --parents -- run.py serve.py start_demo.py setup_delta.py requirements.txt requirements-web.txt \
    config/pipeline.json config/services.csv design/model.json design/sql/checks.sql \
    payer/*.py payer/sql/*.sql payer/web/index.html payer/web/ui.js payer/web/ui.css \
    samples/{demo,hapi}/serving/current.json \
    samples/demo/serving/f961a391d92530cba8a7f42c.sqlite \
    samples/hapi/serving/109fb8b92eed2bba35f1cfd4.sqlite "$app/"
cd "$app"
export PATH="$base/.venv/bin:$PATH"
if [[ $mode == --serve-only ]]; then
    # No pip, Java, Spark or HAPI in the dashboard-only path.
    "$py" - "$lake" <<'PY'
from pathlib import Path
from payer.store import opened
import sys
with opened(Path(sys.argv[1]), "demo", samples=None) as (_, metadata):
    print("Verified local release", metadata["snapshot_id"])
PY
    "$py" serve.py --data "$lake"
    exit 0
fi
if [[ ! -x $py ]]; then
    python3.12 -m venv "$base/.venv"
fi
# Keep an existing environment if it meets the pinned requirements.
if ! "$py" -m pip install --no-index --quiet --no-input -r requirements.txt 2>/dev/null; then
    printf 'Installing project dependencies. The first setup may take several minutes.\n'
    "$py" -m pip install --timeout 120 --retries 4 --no-input -r requirements.txt
fi
"$py" -m pip check
# Reuse verified Windows JARs when present. A clean checkout caches them in Ubuntu.
jars="$base/jars"
[[ ! -L $jars ]] || stop "Linked JAR cache is unsupported."
mkdir -p -- "$jars"
mkdir -p runs/jars
for lib in delta-spark_2.13-4.0.0.jar delta-storage-4.0.0.jar; do
    if [[ -f "$src/runs/jars/$lib" ]]; then
        cp -- "$src/runs/jars/$lib" runs/jars/
    elif [[ -f "$jars/$lib" && ! -L "$jars/$lib" ]]; then
        cp -- "$jars/$lib" runs/jars/
    fi
done
"$py" setup_delta.py
for lib in runs/jars/*.jar; do
    [[ -e "$jars/${lib##*/}" || -L "$jars/${lib##*/}" ]] || cp -- "$lib" "$jars/"
done
case "$mode" in
    --hapi) "$py" run.py --source hapi --data "$lake" ;;
    --no-serve|--check) "$py" start_demo.py --data "$lake" "$mode" ;;
    run) "$py" start_demo.py --data "$lake" ;;
esac
