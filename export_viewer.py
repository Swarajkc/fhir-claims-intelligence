"""Package two approved aggregate snapshots as one offline, interactive HTML document."""
import argparse
import json
from pathlib import Path
import hashlib, base64
from payer.common import HOME, require, read
from payer.store import bundle
from payer.review import review


SAMPLES = {'hapi': {'sha256': '0b98e7950fba22e68637c65d20c26a125663d6d5ecdb0715398dffd03d463751', 'snapshot_id': '109fb8b92eed2bba35f1cfd4'}, 'demo': {'sha256': '2c0c7d2a37da63646b5816d8106347433640e904b7ef76c252a09b63d8a2bc66', 'snapshot_id': 'f961a391d92530cba8a7f42c'}}


def render():
    # Export only the pinned test samples. Never follow a fresh local release.
    data = HOME / "samples"
    web = HOME / "payer/web"
    html, css, js = [(web / n).read_text(encoding="utf8") for n in ("index.html","ui.css","ui.js")]
    snapshots = {}
    for name, approved in SAMPLES.items():
        require(read(data / name / "serving/current.json") == approved, "Unreviewed snapshot")
        snapshots[name] = bundle(data, name)
        snapshots[name]["meta"]["packaged"] = True
        snapshots[name]["review"] = review(snapshots[name])
    raw = json.dumps(snapshots, ensure_ascii=True, separators=(",",":"))
    raw = raw.replace("<", "\\u003c").replace("&", "\\u0026").replace(">", "\\u003e")
    html = html.replace('<link rel="stylesheet" href="ui.css">', "<style>" + css + "</style>")
    script = "window.OFFLINE=" + raw + ";\n" + js
    sha = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    policy = f"default-src 'none'; script-src 'sha256-{sha}'; style-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'"
    html = html.replace("<head>", '<head><meta http-equiv="Content-Security-Policy" content="' + policy + '">')
    html = html.replace('<script src="ui.js"></script>', "<script>" + script + "</script>")
    return html


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=HOME / "runs" / "sample-viewer.html")
    args = p.parse_args()
    content = render()
    args.out.parent.mkdir(exist_ok=True, parents=True)
    with args.out.open("x", encoding="utf8") as f:
        f.write(content)
    print("Exported", args.out)
