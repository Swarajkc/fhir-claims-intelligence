"""Manual pipeline entry point for Windows CMD or a POSIX terminal."""
import argparse
import logging
import os
from pathlib import Path

from payer.common import HOME, DEMO, FHIR, now, read, require, save, writer


def execute(args):
    from payer.lake import spark_local
    from payer.bronze import merge_batch
    from payer.extract import extract

    base = args.data.resolve()
    if base.is_relative_to(HOME) and not base.is_relative_to(HOME / "data"):
        raise ValueError("Use the ignored data folder or a private location outside this repository.")
    root = base / args.source
    if root.is_symlink():
        raise ValueError("Source directories cannot be symbolic links.")
    with writer(root):
        if args.reuse:
            run = read(root / "bronze.json")
            require(run and run["source_system"] == (DEMO if args.source == "demo" else FHIR),
                    "No committed Bronze for this source")
        else:
            run = extract(root, args.source, args.mode, args.revision)
        spark = spark_local(root, args.jars, args.threads)
        try:
            if not args.reuse:
                merge_batch(spark, root, run)
            print("PASS  Bronze batch", run["batch_id"], flush=True)
            if args.through != "bronze":
                from payer.pipeline import build
                build(spark, root, run, args.through)
        finally:
            spark.stop()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", choices=("demo", "hapi"), default="demo")
    p.add_argument("--data", type=Path, default=HOME / "data")
    p.add_argument("--mode", choices=("auto", "full", "incremental"), default="auto")
    p.add_argument("--revision", type=int, default=1, choices=(1, 2), help="Synthetic source revision")
    p.add_argument("--reuse", action="store_true", help="Rebuild from the last committed Bronze versions")
    p.add_argument("--through", choices=("bronze", "silver", "gold", "publish"), default="publish")
    p.add_argument("--threads", type=int, default=2, choices=(1, 2, 3, 4))
    local = HOME / "runs/jars"
    p.add_argument("--jars", type=Path, default=local if local.exists() else None)
    args = p.parse_args()
    if args.reuse and args.mode != "auto":
        p.error("--reuse skips extraction. Omit --mode.")
    if args.source == "hapi" and args.revision != 1:
        p.error("--revision applies only to the generated demo")
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        execute(args)
    except Exception as exc:
        # Avoid URL, SQL plan, malformed values and payloads in routine logs.
        reason = str(exc) if type(exc) in (ValueError, RuntimeError) else type(exc).__name__
        logging.error("Stopped without promoting a failed candidate. %s", reason[:250])
        if args.source == "demo" and os.environ.get("CLAIMS_LOCAL_DEBUG") == "1":
            raise
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
