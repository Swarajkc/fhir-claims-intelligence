"""Serve the last validated release, with packaged samples on a fresh install."""
import argparse
from pathlib import Path
import uvicorn
from payer.api import make_app
from payer.common import HOME

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--data", type=Path, default=HOME / "data")
    a = p.parse_args()
    uvicorn.run(make_app(a.data.resolve()), host="127.0.0.1", port=a.port, access_log=False,
                proxy_headers=False, server_header=False, limit_concurrency=24)
