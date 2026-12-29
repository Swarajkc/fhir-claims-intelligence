"""Stage the two pinned JVM libraries for local Spark. Run after pip install."""
import hashlib
from pathlib import Path
import requests

JARS = {
    "delta-spark_2.13": "538511702aae0ef6973a6a70af3d4543c9009f8edbed786a00737e2d3cd7f04e",
    "delta-storage": "9bdb9fb450f1e119eba53feb427f331b0d09072d26485b8273883ad72c9a2e1d",
}


def setup():
    directory = Path(__file__).resolve().parent / "runs" / "jars"
    directory.mkdir(exist_ok=True, parents=True)
    for artifact, expected in JARS.items():
        dest = directory / f"{artifact}-4.0.0.jar"
        if dest.exists():
            body = dest.read_bytes()
        else:
            url = f"https://repo.maven.apache.org/maven2/io/delta/{artifact}/4.0.0/{dest.name}"
            response = requests.get(url, timeout=120)
            response.raise_for_status()
            body = response.content
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError(f"Unexpected artifact digest. Check {dest.name} before proceeding.")
        if not dest.exists():
            with dest.open("xb") as out:
                out.write(body)
        print("Verified", dest.name)


if __name__ == "__main__":
    setup()
