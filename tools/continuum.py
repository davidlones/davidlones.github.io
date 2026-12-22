"""Offline Pages build from approved Git inputs. Never import a recovery directory."""

import html
import os
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
import archive_readers as readers
from site_sync import ROOT, SECRET, digest, files

POLICY = json.loads((ROOT / "config/continuum.json").read_text())
SUPPLEMENTS = json.loads((ROOT / "config/public-files.json").read_text())["pages_only"]
BASE = ROOT / "_site/continuum"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def save(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value, separators=(",", ":"), sort_keys=True))


def object_id(value):
    data = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
    key = digest(data)
    path = BASE / "objects" / (key + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not POLICY["deduplicate"] or not path.exists():
        path.write_bytes(data)
    return key


def projection(blob):
    # No historical HTML, styles, scripts, handlers, hrefs or live requests.
    doc = BeautifulSoup(git("cat-file", "blob", blob), "html.parser")
    icons = []
    for icon in doc.select(".desktop .icon"):
        label = icon.get_text(" ", strip=True) or icon.get("aria-label", "")
        src = icon.img.get("src", "") if icon.img else ""
        if not src.startswith("data:image/svg+xml;"):
            src = ""
        icons.append([label, src])
    return object_id(
        dict(
            title=doc.title.get_text(strip=True) if doc.title else "Desktop",
            icons=icons,
            text="" if icons else doc.get_text(" ", strip=True)[:300],
        )
    )


def history():
    deployments = []
    for row in (ROOT / "config/deployments.tsv").read_text().splitlines():
        number, rev, when, env = row.split("\t")
        if (
            env != "github-pages"
            or not number.isdigit()
            or not re.fullmatch("[a-f0-9]{40}", rev)
        ):
            raise ValueError("Invalid deployment")
        deployments.append(dict(id=number, revision=rev, date=when))

    main = git("rev-parse", "HEAD").decode().strip()
    revisions = git("log", "--format=%H", "--", "site/index.html").decode().split()
    selected = set(
        revisions[: POLICY["retain"]]
        + POLICY["legacy_previews"]
        + [main, deployments[0]["revision"]]
    )
    allow = set(files()) | set(
        json.loads((ROOT / "config/legacy-files.json").read_text())
    )
    allow.difference_update(POLICY["exclude"])
    index, cache, documents = [], {}, {}
    for rev in sorted(selected):
        stamp = int(git("show", "-s", "--format=%ct", rev))
        date = (
            datetime.fromtimestamp(stamp, timezone.utc)
            .isoformat()
            .replace("+00:00", "Z")
        )
        prefix = "" if rev in POLICY["legacy_previews"] else "site/"
        tree = {}
        for line in (
            git("ls-tree", "-rz", rev, "--", prefix or ".").decode().split("\0")
        ):
            if not line:
                continue
            meta, name = line.split("\t", 1)
            if (
                meta.startswith("100")
                and name.startswith(prefix)
                and name[len(prefix) :] in allow
            ):
                tree[name[len(prefix) :]] = meta.split()[2]
        blob = tree["index.html"]
        if blob not in cache:
            cache[blob] = projection(blob)
        doc = tree.get("david-gpt2-gemma.html")
        if doc and doc not in documents:
            article = BeautifulSoup(git("cat-file", "blob", doc), "html.parser")
            documents[doc] = object_id(article.get_text("\n", strip=True))
        index.append(
            dict(
                date=date,
                revision=rev,
                mode="recorded",
                previewMode="reconstructed",
                manifest=object_id(tree),
                desktop=cache[blob],
                article=documents.get(doc),
            )
        )
    index.sort(key=lambda x: x["date"])
    # Only match identical desktop blobs. A deployment may use a different document tree.
    paths = [
        d["revision"] + ":" + path
        for d in deployments
        for path in ["site/index.html", "index.html"]
    ]
    blobs = subprocess.check_output(
        ["git", "cat-file", "--batch-check=%(objectname)"],
        input="".join(p + "\n" for p in paths),
        text=True,
        cwd=ROOT,
    ).splitlines()
    lookup = {r["desktop"]: r["revision"] for r in index}
    for d, site, root in zip(deployments, blobs[::2], blobs[1::2]):
        blob = root if site.endswith(" missing") else site
        if blob in cache:
            d["preview"] = (
                d["revision"] if d["revision"] in selected else lookup[cache[blob]]
            )
    save(BASE / "catalog/deployments.json", deployments)
    save(BASE / "catalog/timeline.json", index)
    save(
        BASE / "catalog/provenance.json",
        dict(
            source="Git commit and blob IDs, UTC committer dates",
            revision=main,
            objects="SHA-256 of JSON bytes",
            deployments="Deployment requests, not outcomes",
            modes={
                "recorded": "Source manifest",
                "reconstructed": "Script-free projection",
                "speculative": "Disabled. Requires independent synthetic store and explicit selection.",
            },
        ),
    )
    print("Historical source revisions", len(index), "desktop projections", len(cache))


def readers_and_map(out):
    directory = out / "documents"
    directory.mkdir(exist_ok=True)
    links = []
    for path in files():
        if path in POLICY["exclude"] or not path.endswith(".md"):
            continue
        slug = readers.SOURCES.get(path, Path(path).stem.lower().replace("_", "-"))
        data = (out / path).read_bytes()
        title, body = readers.markdown(
            data.decode(), path, slug, set(files()) & set(readers.SOURCES)
        )
        (directory / (slug + ".html")).write_text(
            readers.page(slug, title, body, "/" + path, digest(data))
        )
        links.append(
            f'<li><a href="/documents/{slug}.html">{html.escape(title)}</a></li>'
        )
    chat = json.loads((out / "chat-openapi.json").read_text())
    guides = {
        "chat-api": readers.api(chat),
        "knowledge-api": readers.api(
            json.loads((out / "knowledge-openapi.json").read_text())
        ),
        "capabilities": readers.capabilities(
            json.loads((out / "assets/sol-root-api.json").read_text()), chat["paths"]
        ),
        "programs": "".join(
            "<h2>" + readers.link(url, title) + "</h2><p>" + html.escape(text) + "</p>"
            for title, url, text, _ in readers.PROGRAMS
        ),
        "research": "<ul>" + "".join(links) + "</ul>",
        "site-map": "<ul>"
        + "".join(
            "<li>" + readers.link("/" + n, n) + "</li>"
            for n in files()
            if n.endswith(".html") and n not in POLICY["exclude"]
        )
        + "</ul>",
    }
    for slug, body in guides.items():
        title = readers.GUIDES[slug]
        (directory / (slug + ".html")).write_text(readers.page(slug, title, body))
        links.append(
            f'<li><a href="/documents/{slug}.html">{html.escape(title)}</a></li>'
        )
    (directory / "index.html").write_text(
        readers.page("", "SOL-37 documents", "<ul>" + "".join(links) + "</ul>")
    )
    path = out / "programs/star-map.html"
    source = path.read_text()
    start = source.index('<script src="https://unpkg.com/react@')
    marker = '<script type="text/babel">'
    jsx, tail = source.split(marker)[1].split("</script>", 1)
    result = subprocess.run(
        [str(ROOT / "node_modules/.bin/esbuild"), "--loader=jsx", "--minify"],
        input=jsx,
        text=True,
        capture_output=True,
        check=True,
    )
    scripts = ""
    for name in ["react", "react-dom"]:
        package = ROOT / "node_modules" / name
        (out / "pages" / (name + ".js")).write_bytes(
            (package / "umd" / (name + ".production.min.js")).read_bytes()
        )
        (out / "pages" / (name + ".LICENSE.txt")).write_bytes(
            (package / "LICENSE").read_bytes()
        )
        scripts += f'<script src="/pages/{name}.js"></script>'
    (out / "pages/star-map.js").write_text(result.stdout)
    path.write_text(
        source[:start] + scripts + '<script src="/pages/star-map.js"></script>' + tail
    )


def inventory(out, services, adapted):
    rows, seen, total = {}, {}, 0
    service = {
        x["path"] if x["path"].endswith(".html") else x["path"] + "/index.html"
        for x in services
    }
    for p in sorted(out.rglob("*")):
        if p.is_symlink():
            raise ValueError("Symlink in output")
        if not p.is_file():
            continue
        name = p.relative_to(out).as_posix()
        data = p.read_bytes()
        total += len(data)
        if len(data) > POLICY["asset_bytes"] or SECRET.search(data):
            raise ValueError("Review required: " + name)
        key = digest(data)
        status = (
            "service-dependent"
            if name in service
            else (
                "snapshot-backed"
                if name.startswith("continuum/")
                else (
                    "optimized"
                    if name == "programs/star-map.html"
                    else "fully mirrored"
                )
            )
        )
        entry = dict(status=status, bytes=len(data), sha256=key)
        if name in adapted:
            entry["liveWidgets"] = True
            entry["status"] = "service-dependent"
            entry["documentPreserved"] = True
        if name in SUPPLEMENTS:
            entry["source"] = SUPPLEMENTS[name]["source"]
            if name.endswith(".webp"):
                entry["status"] = "optimized"
            if name.endswith((".html", ".json")):
                entry["status"] = "snapshot-backed"
        if key in seen:
            entry["duplicateOf"] = seen[key]
        seen[key] = name
        rows[name] = entry
    save(BASE / "inventory.json", rows)
    print(
        "Artifact before inventory",
        total,
        "bytes;",
        len(rows) - len(seen),
        "duplicate paths",
    )


def verify(out):
    rows = json.loads((BASE / "inventory.json").read_text())
    assert set(rows) == {
        p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()
    } - {"continuum/inventory.json"}
    total = (BASE / "inventory.json").stat().st_size
    snapshot = 0
    count = 0
    sensitive = re.compile(
        rb"(?i)(?:-----BEGIN [A-Z ]*PRIVATE KEY|\bBearer\s+[a-z0-9._-]{36,}|\bAIza[\w-]{35}\b|\bxox[baprs]-[\w-]{20,}|\b[0-9]{3}-[0-9]{2}-[0-9]{4}\b)"
    )
    for name, row in rows.items():
        data = (out / name).read_bytes()
        assert digest(data) == row["sha256"] and len(data) == row["bytes"]
        total += len(data)
        if name.startswith("continuum/"):
            snapshot += len(data)
        assert not sensitive.search(data), name
        assert not any(
            x.encode() in data or name.endswith(x) for x in POLICY["exclude"]
        ), name
        assert not name.endswith(
            (".env", ".pem", ".key", ".sqlite", ".safetensors", ".gguf", ".img", ".pt")
        ), name
        if name.startswith("continuum/objects/"):
            assert Path(name).stem == digest(data)
        if (
            name.endswith(".html")
            and name in files()
            and name not in POLICY["live_only"]
        ):
            text = lambda data: BeautifulSoup(data.decode(), "html.parser").get_text(
                " ", strip=True
            )
            assert text((ROOT / "site" / name).read_bytes()) in text(data), name
            count += 1
    assert total <= POLICY["deployment_bytes"]
    assert snapshot <= POLICY["snapshot_bytes"]
    stats = dict(
        line.split(": ") for line in git("count-objects", "-v").decode().splitlines()
    )
    assert (int(stats["size-pack"]) + int(stats["size"])) * 1024 <= POLICY[
        "repository_bytes"
    ]
    if os.environ.get("CONTINUUM_FALLBACK") == "true":
        assert not (BASE/"catalog").exists()
        assert not (BASE/"objects").exists()
        assert "mode=timeline" not in (out/"pages/archive-mode.js").read_text()
        print("PASS privacy-filtered fallback",total)
        return
    timeline = json.loads((BASE / "catalog/timeline.json").read_text())
    assert timeline and timeline == sorted(timeline, key=lambda r: r["date"])
    for r in timeline:
        assert r["mode"] == "recorded" and r["previewMode"] == "reconstructed"
        for key in ["manifest", "desktop", "article"]:
            if r[key]:
                assert "continuum/objects/" + r[key] + ".json" in rows
        tree = json.loads((BASE / "objects" / (r["manifest"] + ".json")).read_text())
        assert not set(tree).intersection(POLICY["exclude"])
        prefix = "" if r["revision"] in POLICY["legacy_previews"] else "site/"
        assert (
            git("rev-parse", r["revision"] + ":" + prefix + "index.html")
            .decode()
            .strip()
            == tree["index.html"]
        )
    print(
        "PASS",
        count,
        "complete HTML text comparisons,",
        total,
        "bytes including",
        snapshot,
        "historical bytes",
    )
