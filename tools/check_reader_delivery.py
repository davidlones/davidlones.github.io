"""Compare locally built pages with header variants from the public HTTPS endpoint."""

import argparse, json, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from bs4 import BeautifulSoup
from archive_readers import ORIGIN, route


def probe(task):
    path, expected, accept, method = task
    url = ORIGIN + path
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "response"
        headers = Path(tmp) / "headers"
        r = subprocess.run(
            [
                "curl",
                "-sS",
                "--max-time",
                "40",
                "-H",
                "Accept: " + accept,
                "-o",
                str(file),
                "-D",
                str(headers),
                "-w",
                "%{http_version} %{http_code}",
                *(["--head"] if method == "HEAD" else []),
                url,
            ],
            capture_output=True,
            text=True,
        )
        protocol, status = r.stdout.split() if r.stdout.strip() else ("", "000")
        h = (
            {
                k.lower(): v.strip()
                for line in headers.read_text().splitlines()
                if ":" in line
                for k, v in [line.split(":", 1)]
            }
            if headers.exists()
            else {}
        )
        body = file.read_bytes() if file.exists() and method == "GET" else b""
        ok = (
            status == "200"
            and h.get("content-type", "").lower() == "text/html; charset=utf-8"
            and h.get("content-disposition") == "inline"
            and (method == "HEAD" or body == expected)
        )
        return dict(
            url=url,
            accept=accept,
            method=method,
            status=status,
            http=protocol,
            bytes=len(body),
            mime=h.get("content-type"),
            disposition=h.get("content-disposition"),
            location=h.get("location"),
            vary=h.get("vary"),
            robots=h.get("x-robots-tag"),
            sha256=sha256(body).hexdigest() if body else None,
            expected=sha256(expected).hexdigest(),
            passed=ok,
            error=r.stderr,
        )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("directory", type=Path, help="Built documents directory")
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    inventory = {}
    tasks = []
    for f in sorted(args.directory.glob("*.html")):
        path = route("" if f.stem == "index" else f.stem)
        body = f.read_bytes()
        soup = BeautifulSoup(body, "html.parser")
        assert (
            soup.select_one("main > article > h1")
            and soup.select_one("link[rel=canonical]")["href"] == ORIGIN + path
        )
        raw = soup.select_one('footer a[href$="?format=raw"]')
        inventory[path] = soup.select_one("meta[name=source-revision]")["content"]
        if raw:
            inventory[raw["href"]] = inventory[path]
        for accept in ("text/html", "*/*"):
            for method in ("HEAD", "GET"):
                tasks.append((path, body, accept, method))
    assert tasks
    (args.output / "inventory.json").write_text(json.dumps(inventory, indent=2))
    with ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(probe, tasks))
    (args.output / "delivery.json").write_text(json.dumps(rows, indent=2))
    print(len(rows), "checks,", sum(r["passed"] for r in rows), "passed")
    if not all(r["passed"] for r in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
