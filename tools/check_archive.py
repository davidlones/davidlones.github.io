"""GET-only external archive probes. Reports contain metadata, no cookies or API payloads."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from html import escape as esc
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import json
import requests
from bs4 import BeautifulSoup

ORIGIN = "https://sol.system42.one"
PROFILES = {
    "browser": (
        "Mozilla/5.0 Chrome/131.0 Safari/537.36",
        "text/html,application/xhtml+xml",
    ),
    "historical": (
        "Mozilla/4.0 (compatible; MSIE 6.0; Windows NT 5.1)",
        "text/html,*/*;q=0.5",
    ),
    "plain": ("curl/8.4.0", "text/plain, text/markdown"),
    "parser": ("SOL-Archive-Check/1.0", "*/*"),
}
CORE = [
    "/",
    "/legacy.html",
    "/documents/",
    "/documents/research.html",
    "/documents/site-server-readme.html",
    "/documents/dream-cycle.html",
    "/documents/chat-api.html",
    "/README.md",
    "/README.md?format=raw",
    "/posts/the-dream-cycle-artificial-neuroplasticity-2026-08-16.md",
    "/downloads/saayn/MANIFEST.md",
    "/downloads/saayn/MANIFEST.md?format=raw",
    "/site-index.json",
    "/knowledge-index.json",
    "/sitemap.xml",
    "/chat-openapi.json",
    "/knowledge-openapi.json",
    "/api/logbook/openapi.json",
    "/speech/openapi.json",
    "/api/mcp/sol/discovery.json",
    "/root-capabilities.html",
    "/sitemap.html",
    "/projects/",
    "/llms.txt",
    "/sitemap-index.html",
    "/crawl-index.html",
    "/retrieval-check/",
    "/retrieval-diagnostics.html",
    "/retrieval-check/minimal.html",
    "/retrieval-check/sample.md",
    "/retrieval-check/sample.xml",
    "/retrieval-check/sample.json",
]
MATRIX = set(
    CORE[:16] + ["/retrieval-check/sample.md", "/retrieval-check/minimal.html"]
)


def probe(job):
    path, profile, origin, expected = job
    ua, accept = PROFILES[profile]
    base = "http://127.0.0.1:8888" if origin else ORIGIN
    url = base + path
    row = dict(
        requested=url, profile=profile, accept=accept, redirects=[], result="error"
    )
    try:
        for _ in range(5):
            r = requests.get(
                url,
                headers={"User-Agent": ua, "Accept": accept},
                timeout=25,
                allow_redirects=False,
            )
            if not r.is_redirect:
                break
            row["redirects"].append([url, r.status_code])
            url = urljoin(url, r.headers["Location"])
            if urlsplit(url).netloc != urlsplit(base).netloc:
                raise ValueError("external redirect")
        h = r.headers
        kind = h.get("Content-Type", "").lower()
        raw = r.content
        row.update(
            final=url,
            status=r.status_code,
            mime=kind,
            disposition=h.get("Content-Disposition", ""),
            bytes=len(raw),
            sha256=sha256(raw).hexdigest(),
            cache=h.get("CF-Cache-Status", ""),
            cache_control=h.get("Cache-Control", ""),
            vary=h.get("Vary", ""),
            age=h.get("Age", ""),
            link=h.get("Link", ""),
            revision=h.get("ETag") or h.get("Last-Modified", ""),
            title="",
            canonical="",
            scripts=0,
            dependency="machine format",
            characters=0,
        )
        if r.status_code != 200:
            row["result"] = "HTTP " + str(r.status_code)
            return row
        text = raw.decode("utf-8-sig")
        if "text/html" in kind:
            soup = BeautifulSoup(text, "lxml")
            row["scripts"] = len(soup.find_all("script", src=True)) + len(
                soup.select('script:not([src]):not([type="application/ld+json"])')
            )
            row["canonical"] = str(
                (soup.select_one("link[rel=canonical]") or {}).get("href", "")
            )
            row["title"] = soup.title.get_text(" ", strip=True) if soup.title else ""
            row["revision"] = (soup.select_one("meta[name=source-revision]") or {}).get(
                "content", row["revision"]
            )
            for t in soup.select("script,style,template,title"):
                t.decompose()
            text = " ".join(soup.stripped_strings)
            row["dependency"] = (
                "no scripts"
                if not row["scripts"]
                else "interactive · check static alternative"
            )
            row["h1"] = len(soup.find_all("h1"))
            row["missing_alt"] = len(soup.select("img:not([alt])"))
            if path == "/crawl-index.html":
                links = [a["href"] for a in soup.select("a[href]")]
                for word in ("reader view", "raw source"):
                    row[word] = [
                        a["href"]
                        for a in soup.select("a[href]")
                        if word in a.text.lower()
                    ]
                row["same_link_count"] = len(
                    set(row.pop("reader view")) & set(row.pop("raw source"))
                )
                assert not row["same_link_count"], "reader and raw URL collision"
            if path.startswith("/documents/"):
                assert (
                    row["title"] and row["h1"] and row["canonical"] == ORIGIN + path
                ), "missing title, heading or canonical"
                assert (
                    row["disposition"] == "inline" and "charset=utf-8" in kind
                ), "wrong reader headers"
                assert (
                    not row["scripts"] and not row["missing_alt"] and len(text) > 100
                ), "static content"
                if expected:
                    assert row["revision"] == expected, "reader revision"
        elif "json" in kind:
            json.loads(text)
        elif "xml" in kind:
            from xml.etree.ElementTree import fromstring

            fromstring(text)
        if path.startswith("/documents/"):
            assert "text/html" in kind, "reader MIME"
        if "?format=raw" in path:
            assert "text/markdown" in kind, "raw MIME"
            if expected:
                assert row["sha256"] == expected, "source bytes"
        row.update(characters=len(text), result="pass" if text.strip() else "empty")
    except Exception as e:
        row["result"] = type(e).__name__ + " " + str(e)[:110]
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prefix", type=Path)
    ap.add_argument("--inventory", type=Path)
    ap.add_argument("--origin", action="store_true")
    args = ap.parse_args()
    paths = dict.fromkeys(CORE, "")
    if args.inventory:
        paths.update(json.loads(args.inventory.read_text()))
    jobs = [
        (p, profile, args.origin, rev)
        for p, rev in paths.items()
        for profile in (
            PROFILES if p in MATRIX or p.startswith("/documents/") else ["parser"]
        )
    ]
    with ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(probe, jobs))
    stamp = datetime.now(timezone.utc).isoformat()
    args.prefix.with_suffix(".json").write_text(
        json.dumps(dict(at=stamp, rows=rows), indent=2)
    )
    columns = [
        "requested",
        "profile",
        "status",
        "result",
        "mime",
        "disposition",
        "bytes",
        "characters",
        "h1",
        "missing_alt",
        "canonical",
        "vary",
        "sha256",
        "title",
        "dependency",
        "cache",
        "revision",
        "final",
        "redirects",
    ]
    out = [
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>SOL archive checks</title><style>body{font:1rem/1.55 sans-serif}td,th{border:1px solid #345;padding:.4em;overflow-wrap:anywhere;min-width:7em}table{border-collapse:collapse}a{color:#004579}</style><main><h1>SOL archive checks</h1><p>'
        + stamp
        + " · GET requests without JavaScript. A pass confirms transport and parsing for the tested format. It does not establish ingestion or WCAG conformance.</p><table><caption>Results by URL and client</caption><thead><tr>"
    ]
    out.extend('<th scope="col">' + c + "</th>" for c in columns)
    out.append("</tr></thead><tbody>")
    for row in rows:
        out.append(
            '<tr><th scope="row">'
            + esc(row["requested"])
            + "</th>"
            + "".join("<td>" + esc(str(row.get(c, ""))) + "</td>" for c in columns[1:])
            + "</tr>"
        )
    out.append("</tbody></table></main></html>")
    args.prefix.with_suffix(".html").write_text("".join(out))
    print(len(rows), "requests", sum(x["result"] == "pass" for x in rows), "passed")


if __name__ == "__main__":
    main()
