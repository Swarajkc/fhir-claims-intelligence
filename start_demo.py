"""Run the local synthetic demo from the activated project environment.

Save beside run.py and use 'python start_demo.py'. Uses an already prepared environment. No HAPI requests.
Any pending demo batch in the selected folder is resumed on a compatible run.
The separate demo directory is shared by the pipeline and the web server.
"""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

PROJECT = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
JAVA = "java.exe" if WINDOWS else "java"


def java_homes():
    """Check explicit locations, absolute PATH entries and common JDK installs."""
    for key in ("JAVA_HOME", "JDK_HOME"):
        if os.getenv(key):
            yield Path(os.environ[key].strip('"'))
    for entry in os.get_exec_path():
        folder = Path(entry.strip('"'))
        if folder.is_absolute() and (folder / JAVA).is_file():
            yield (folder / JAVA).resolve().parent.parent
    if WINDOWS:
        for key in ("ProgramW6432", "ProgramFiles"):
            if not os.getenv(key):
                continue
            base = Path(os.environ[key])
            for vendor in ("Microsoft", "Java", "Eclipse Adoptium", "Amazon Corretto", "Zulu"):
                yield from sorted((base / vendor).glob("*"), reverse=True)


def find_java():
    # Inspect metadata before running anything. Never run java from the working directory.
    for home in dict.fromkeys(java_homes()):
        binary = home / "bin" / JAVA
        if not home.is_absolute() or not binary.is_file():
            continue
        try:
            release = (home / "release").read_text(encoding="utf-8")
            version = re.search(r'^JAVA_VERSION="((?:17|21)(?:[.+-][^"]*)?)"', release, re.M)
            if not version:
                continue
            result = subprocess.run([str(binary), "-version"], capture_output=True, timeout=12)
            if result.returncode == 0:
                return home, version.group(1)
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            continue
    raise RuntimeError(
        "Cannot find working Java 17 or 21. If installed, set JAVA_HOME to the JDK folder "
        "(without bin). Otherwise use Windows CMD to run:\n"
        "winget install --id Microsoft.OpenJDK.21 --exact\n"
        "Then open a fresh CMD in the project, activate .venv and retry."
    )


def environment():
    if not all((PROJECT / name).is_file() for name in ("run.py", "serve.py", "setup_delta.py", "payer/lake.py")):
        raise RuntimeError("Save this file in the project folder beside run.py.")
    java_home, version = find_java()
    print(f"PASS  Java {version} and Python {sys.version.split()[0]}", flush=True)
    spec = importlib.util.find_spec("pyspark")
    if not spec or not spec.origin:
        raise RuntimeError(r"Activate the project environment with .venv\Scripts\activate.bat")
    spark_home = Path(spec.origin).resolve().parent
    if not (spark_home / "bin" / ("spark-submit.cmd" if WINDOWS else "spark-submit")).is_file():
        raise RuntimeError("The installed PySpark package has no Spark launcher.")
    from setup_delta import JARS
    for artifact, expected in JARS.items():
        jar = PROJECT / "runs" / "jars" / (artifact + "-4.0.0.jar")
        if not jar.is_file():
            raise RuntimeError("Run python setup_delta.py to prepare the Delta libraries.")
        with jar.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise RuntimeError("Delta library verification failed. Check " + jar.name)
    print("PASS  PySpark launcher found and both Delta libraries verified.", flush=True)
    # Bypass Windows Spark's unquoted Python discovery when the profile contains spaces.
    env = os.environ.copy()
    env.update(JAVA_HOME=str(java_home), SPARK_HOME=str(spark_home),
               PYSPARK_DRIVER_PYTHON=sys.executable, PYSPARK_PYTHON=sys.executable,
               PATH=str(java_home / "bin") + os.pathsep + env.get("PATH", ""))
    return env


def demo_folder(folder):
    if folder is None:
        folder = (Path(os.environ.get("SystemDrive", "C:") + "/") / "FHIRClaimsDemo"
                  if WINDOWS else Path.home() / "FHIRClaimsDemo")
    if folder.is_symlink() or getattr(folder, "is_junction", lambda: False)():
        raise RuntimeError("Choose a dedicated local data folder, outside linked directories.")
    folder = folder.resolve()
    if (not re.fullmatch(r"[a-zA-Z0-9_./:-]+", folder.as_posix())
            or folder == folder.parent or folder.is_relative_to(PROJECT)
            or (WINDOWS and folder.as_posix().startswith("//"))):
        raise RuntimeError("Use --data with a private local path outside the project, without spaces.")
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, help="Dedicated local demo directory without spaces")
    parser.add_argument("--check", action="store_true", help="Check prerequisites only")
    parser.add_argument("--no-serve", action="store_true", help="Stop after publishing")
    args = parser.parse_args()
    env = environment()
    data = demo_folder(args.data)
    print("Synthetic demo directory:", data, flush=True)
    if args.check:
        return 0
    try:
        data.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Preserve a previously selected synthetic revision, including after a failed batch.
        from payer.common import read
        root = data / "demo"
        if root.is_symlink():
            raise RuntimeError("Refusing a linked demo folder.")
        state = read(root / "pending.json") or read(root / "bronze.json", {})
        revision = state.get("revision", 1)
        if revision not in (1, 2):
            raise RuntimeError("Unknown demo revision. Inspect the saved batch.")
        # spark-class2.cmd redirects to an unquoted file in TEMP on Windows.
        with tempfile.TemporaryDirectory(dir=data, prefix="spark-", ignore_cleanup_errors=True) as tmp:
            spark_env = dict(env, TEMP=tmp, TMP=tmp, TMPDIR=tmp)
            code = subprocess.call([sys.executable, str(PROJECT / "run.py"), "--source", "demo",
                                    "--data", str(data), "--revision", str(revision)], env=spark_env, cwd=PROJECT)
    except PermissionError:
        raise RuntimeError("Use --data with a writable private folder without spaces. "
                           "Keep using a normal, non-administrator terminal.") from None
    if code:
        print("The pipeline stopped. Dashboard startup skipped.", flush=True)
        return code
    from payer.store import opened
    with opened(data, "demo", samples=None) as (_, metadata):
        if metadata["packaged"] or metadata["state"] != "VALIDATED":
            raise RuntimeError("Local publication was not validated.")
    print("PASS  Validated local demo. Select Synthetic demo and look for Local run.", flush=True)
    if args.no_serve:
        return 0
    return subprocess.call([sys.executable, str(PROJECT / "serve.py"), "--data", str(data)],
                           env=env, cwd=PROJECT)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except RuntimeError as exc:
        print("STOP.", exc, file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print("STOP. Launcher check failed.", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
