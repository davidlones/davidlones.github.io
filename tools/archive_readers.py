"""Build the script-free public archive from reviewed sources. No network calls."""

from datetime import datetime, timezone
from hashlib import sha256
from html import escape as e
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote, quote
from collections import defaultdict
import re, json, tempfile, shutil
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt

ORIGIN = "https://sol.system42.one"
SOURCES = {
    "README.md": "site-server-readme",
    "SOL_ARCHIVE_OPERATIONAL_HISTORY.md": "archive-operational-history",
    "OPERATIONAL_PHILOSOPHY.md": "operational-philosophy",
    "SCREENSAVER_README.md": "screensaver-readme",
    "ORB_BROADCAST_VISUALIZER_SUMMARY.md": "orb-broadcast-visualizer",
    "ORB_HOLD_NARRATION_SCRIPT.md": "orb-hold-narration",
    "api-reference.md": "api-reference",
    "downloads/saayn/MANIFEST.md": "saayn-manifest",
    "davedot/README.md": "davedot-provenance",
    "posts/the-dream-cycle-artificial-neuroplasticity-2026-08-16.md": "dream-cycle",
    "posts/what-if-a-local-ai-could-dream-2026-08-16.md": "artificial-neuroplasticity",
    "posts/generation-001-lineage-ensemble-screenplay-log-2026-08-15.md": "generation-001-lineage",
    "posts/random-the-first-learned-environment.md": "random-the-first-learned-environment",
    "posts/2025.md": "awareness-economy",
    "posts/Patio_as_Living_Room.md": "patio-as-living-room",
    "sol37/posts/hello-world.md": "hello-world",
    "downloads/neoriris-modpack-readme.md": "neoriris-modpack",
    "downloads/neoriris-portal-door-mod-overview.md": "neoriris-portal-door",
    "downloads/neoriris-seven-segment-bit-code.md": "neoriris-seven-segment",
    "downloads/sol-tdongle/README.md": "sol-tdongle",
    "downloads/solbridge-changelog.md": "solbridge-changelog",
    "downloads/solbridge-readme.md": "solbridge",
    "video/v12044gd0000d98vv8nog65oobh9eqdg-compressed-h264-revised-transcription.md": "video-transcription",
    "knowledge/system-screenplay_log.md": "annotated-system",
    "knowledge/lore.md": "lore",
    "knowledge/log37.md": "log37",
    "knowledge/sol-readme.md": "sol-readme",
}
GUIDES = {
    "dave-dot": "Dave Dot title slide",
    "state-health": "Understanding the public state health check",
    "programs": "How the programs work",
    "chat-api": "Chat API",
    "knowledge-api": "Knowledge API",
    "capabilities": "Public operations and browser tools",
    "dosbox": "DOSBox virtual drive",
    "knowledge": "Knowledge and screenplay catalog",
    "resources": "Public resource directory",
    "site-map": "Site map by directory",
    "research": "Research reading list",
}
PROGRAMS = [
    (
        "DOSBox",
        "/programs/dosbox.html",
        "The browser emulator loads the core of its virtual drive first. The remaining files stream later. A running emulator can still be waiting for a program file. Compare the two phases in the drive inventory.",
        "/documents/dosbox.html",
    ),
    (
        "Historical and modern star maps",
        "/programs/star-map.html",
        "The map projects sky positions into an interactive view. The browser draws the scene and handles movement. The historical React source records the earlier controls and coordinate calculations. A static reader cannot pan the sky.",
        "/programs/interactive_star_map_v_2_react_web_app.jsx",
    ),
    (
        "SOL and the orb",
        "/programs/orb-assistant.html",
        "The desktop supplies the active window and page context. The assistant uses chat and speech services. Playback needs browser audio permission. The broadcast visualizer describes the separate animated display.",
        "/documents/orb-broadcast-visualizer.html",
    ),
    (
        "Windows 98 and Clippy",
        "/windows98-clippy-showcase.html",
        "A native Win32 chat client uses Microsoft Agent for animation. A host bridge handles modern HTTPS. The guest software needs a compatible Windows environment. The showcase includes installation media.",
        "/legacy.html",
    ),
    (
        "Comic Salon and IRC",
        "/programs/logbook.html",
        "A room bridges text messages between browser and IRC clients. Comic clients can display dialogue as balloons. Live updates require a connection. Posting sends a message to other people.",
        "/irc-cloudflair.html",
    ),
    (
        "SAAYN Spreadsheet GPT-2",
        "/saayn-spreadsheet-gpt2.html",
        "The laboratory connects spreadsheet model parameters to a token generator. A bundle can run offline only if its runtime and parameters are present. The smoke test continues “Mike is quick. He moves” with “ quickly”.",
        "/documents/saayn-manifest.html",
    ),
    (
        "David GPT-2 continuation",
        "/david-gpt2-gemma.html",
        "A prompt seeds a model continuation. Ensemble experiments compare successive outputs. Generation requires an available inference service. The lineage log preserves an example independently of that service.",
        "/documents/generation-001-lineage.html",
    ),
    (
        "Elliott’s Tower",
        "/elliotts-tower/",
        "A reader pairs screenplay text with recorded narration. The edition manifest organizes the text and audio. Playback depends on media support and the selected stream. Follow the screenplay links to read without sound.",
        "/screenplay-logs/",
    ),
    (
        "Radio Observatory",
        "/programs/radio.html",
        "The browser presents observations from remote receivers. The server collects signals and provides audio and status. A missing stream does not establish silence on a frequency. See the public API guide for available interfaces.",
        "/documents/api-reference.html",
    ),
]
CSS = """body{margin:1em auto;padding:0 5%;max-width:48em;font:112%/1.6 Georgia,serif;color:#142637;background:#fff;overflow-wrap:anywhere}
main,article,nav,footer{display:block}nav,footer{font:1rem/1.6 sans-serif;padding:1em 0;border-top:3px solid #11675e}
h1,h2,h3{font-family:sans-serif;line-height:1.25;color:#143657}h1{font-size:1.85em}h2{margin-top:1.6em;font-size:1.4em}
a{color:#004d90;text-underline-offset:.15em}a:visited{color:#65357b}a:focus,[tabindex]:focus{outline:3px solid #994300;background:#fff3bc}
pre{padding:1em;background:#edf3f6;white-space:pre-wrap;word-wrap:break-word}img{max-width:100%;height:auto}
table{border-collapse:collapse;width:100%}th,td{padding:.4em;border:1px solid #778899;text-align:left;vertical-align:top}
.scroll{overflow:auto}blockquote{border-left:4px solid teal;padding-left:1em;margin-left:0}li{margin:.35em 0}"""


def route(slug):
    return "/documents/" + (slug + ".html" if slug else "")


def link(path, title):
    return f'<a href="{e(path)}">{e(title)}</a>'


def code(obj):
    return (
        "<pre><code>"
        + e(json.dumps(obj, ensure_ascii=False, indent=2))
        + "</code></pre>"
    )


def page(slug, title, content, source="", revision="", date=""):
    url = ORIGIN + route(slug)
    footer = link(url, "Permanent HTML link")
    if source:
        footer += " · " + link(source, "Original source")
    if date:
        footer += " · Modified " + e(date)
    if not revision:
        revision = sha256(content.encode()).hexdigest()
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)} | SOL-37</title>
<meta name="description" content="{e(title)} from the public SOL-37 archive. Read the complete account or consult its sources.">
<meta name="source-revision" content="{revision}"><link rel="canonical" href="{url}">
<style>{CSS}</style></head><body><nav><a href="#reading">Skip to text</a> · <a href="/documents/">Archive</a> · <a href="/legacy.html">Compatible view</a> · <a href="/">Desktop</a></nav>
<main id="reading" tabindex="-1"><article><h1>{e(title)}</h1>{content}</article></main>
<footer>{footer}<br>SHA-256 ({'source' if date else 'article body'}) <code>{revision}</code></footer></body></html>"""


def markdown(text, path, fallback, available):
    md = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
    doc = BeautifulSoup(md.render(text), "html.parser")
    title = fallback
    first = doc.find()
    if first and first.name == "h1":
        title = first.get_text(" ", strip=True) or title
        first.replace_with(doc.new_tag("span"))
    seen = {"reading"}
    for h in doc.select("h1,h2,h3,h4,h5,h6,span"):
        label = title if h.name == "span" else h.get_text()
        if h.name == "h1":
            h.name = "h2"
        base = (
            re.sub(r"[^\w -]", "", label.lower()).strip().replace(" ", "-") or "section"
        )
        key = base
        i = 1
        while key in seen:
            key = f"{base}-{i}"
            i += 1
        seen.add(key)
        h["id"] = key
    for tag in doc.select("a[href],img[src]"):
        attr = "src" if tag.name == "img" else "href"
        val = tag[attr]
        # Historic exports used absolute workspace paths for local assets.
        if path == "davedot/README.md" and re.match(
            r"^/home/[^/]+/random/www/davedot/", val
        ):
            val = val[val.index("/davedot/") :]
        if val.startswith("#"):
            # The preserved timeline has four year links without destination IDs.
            if (
                path == "posts/2025.md"
                and val[1:] not in seen
                and val in {"#2014", "#2016", "#2018", "#2020"}
                and "footer--references" in seen
            ):
                tag["href"] = "#footer--references"
                tag["aria-label"] = "Timeline references for " + val[1:]
            if not tag.get_text(strip=True) and not tag.find("img", alt=True):
                tag.string = tag.get("aria-label") or "Section " + val[1:]
            continue
        try:
            u = urlsplit(urljoin(ORIGIN + "/" + path, val))
            if u.scheme not in ("https", "http", "mailto") or u.username or "\\" in val:
                raise ValueError
            if u.netloc == urlsplit(ORIGIN).netloc:
                rel = unquote(u.path).lstrip("/")
                if u.path.startswith("//") or rel.startswith(
                    (".unlisted/", "__browse/", "home/", "mnt/", "media/")
                ):
                    raise ValueError
                if attr == "src" and rel.startswith(("api/", "push/")):
                    raise ValueError
                if rel in available and not u.query:
                    u = u._replace(path=route(SOURCES[rel]))
                tag[attr] = u._replace(scheme="", netloc="").geturl()
            elif attr == "src":
                raise ValueError
            else:
                tag[attr] = u.geturl()
        except ValueError:
            tag.replace_with(tag.get("alt", tag.get_text()))
    for t in doc.select("table"):
        t.wrap(
            doc.new_tag(
                "div",
                attrs={
                    "class": "scroll",
                    "tabindex": "0",
                    "role": "region",
                    "aria-label": "Scrollable table",
                },
            )
        )
        for th in t.select("thead th"):
            th["scope"] = "col"
    return title, str(doc)


def api(spec):
    html = (
        "<p>"
        + e(spec["info"].get("description", ""))
        + "</p><p>Examples show request syntax only. Use public inputs. Check each security declaration and the live service policy before sending anything. Requests can consume compute or save session data.</p>"
    )
    for path, ops in spec["paths"].items():
        for method, item in ops.items():
            if method not in ["get", "post", "put", "delete", "patch"]:
                continue
            html += f'<h2>{e(method.upper()+" "+path)}</h2><p>{e(item.get("summary",""))}</p>'
            params = ops.get("parameters", []) + item.get("parameters", [])
            fields = {
                x["name"]: x.get("example", "archive")
                for x in params
                if x.get("in") == "query" and x.get("required")
            }
            from urllib.parse import urlencode

            example = (
                method.upper()
                + " "
                + path
                + ("?" + urlencode(fields) if fields else "")
            )
            html += "<pre><code>" + e(example) + "</code></pre>"
            if path == "/api/chat" and method == "post":
                html += code({"message": "What is the public archive?"})
            html += "<h3>Security</h3>" + code(
                item.get("security", spec.get("security", "No scheme declared"))
            )
            html += "<h3>Request and response contract</h3>" + code(item)
    if "components" in spec:
        html += "<h2>Shared schemas</h2>" + code(spec["components"])
    return html


def capabilities(data, contracts):
    html = """<p>The <a href="/root-capabilities.html">root capability catalog</a> defines the browser tools. WebMCP requires browser support and an active page. Network requests depend on their own services. Public discovery grants no owner access. Server policies, authentication, rate limits and confirmation still apply. The catalog declares inputs. Where output schemas or credentials are unspecified, consult the service contract before use. This page makes no calls.</p>"""
    for op in data["operations"]:
        mode = (
            "Read only"
            if op["read"]
            else "Active request. Obtain explicit permission for any effect"
        )
        schema = op["schema"]
        example = {
            k: v.get("example", v.get("default", "<" + v.get("type", "value") + ">"))
            for k, v in schema.get("properties", {}).items()
            if k in schema.get("required", [])
        }
        html += (
            '<h2 id="'
            + e(op["name"])
            + '">'
            + e(op["name"])
            + "</h2><p>"
            + e(op["description"])
            + "</p><p>"
            + e(op["family"] + " · " + mode)
            + "</p><pre>"
            + e(op["method"] + " " + op["path"])
            + "</pre><h3>Input</h3>"
            + code(schema)
            + "<h3>Example argument template</h3>"
            + code(example)
        )
        op_spec = contracts.get(op["path"], {}).get(op["method"].lower())
        if op_spec:
            html += "<h3>Response schemas</h3>" + code(op_spec.get("responses", {}))
            html += "<h3>Authentication</h3>" + code(
                op_spec.get("security", "No scheme declared for this operation")
            )
        else:
            html += "<p>Response schema and authentication are unspecified in the browser catalog. Check the endpoint contract and current access policy.</p>"
    for endpoint, names in data["mcp"].items():
        html += "<h2>Public remote MCP</h2><pre>" + e(endpoint) + "</pre>" + code(names)
    return html


def listed(entry):
    path = (entry.get("href") or entry.get("file") or "").lstrip("/")
    if (
        any(entry.get(k) for k in ("private", "unlisted", "draft"))
        or "noindex" in str(entry.get("robots", "")).lower()
    ):
        return False
    if path.startswith(("share/", "sol-codex-tmp/", "docs/")):
        return False
    return not path.lower().endswith((".md", ".markdown")) or path in SOURCES


def catalog(entries):
    groups = defaultdict(list)
    for url, title in sorted(entries):
        if not url.startswith(ORIGIN + "/"):
            continue
        path = urlsplit(url).path.strip("/")
        group = path.split("/")[0] if "/" in path or url.endswith("/") else ""
        groups[group or "Main pages"].append(
            "<li>" + link(url, title or unquote(path) or "Desktop") + "</li>"
        )
    return "".join(
        "<h2>" + e(g) + "</h2><ul>" + "".join(v) + "</ul>"
        for g, v in sorted(groups.items())
    )


def build(root, knowledge, manifest, posts, parse, urls, allowed):
    def approved_file(src):
        return src.is_file() and any(
            src.resolve().is_relative_to(base.resolve()) for base in allowed
        )

    pages = {}
    docs = {}
    available = {}
    for entry in manifest + posts:
        path = (entry.get("href") or entry.get("file") or "").lstrip("/")
        if path not in SOURCES or not listed(entry):
            continue
        src = knowledge / path[10:] if path.startswith("knowledge/") else root / path
        if not approved_file(src):
            continue
        data = src.read_bytes()
        meta, body = parse(data.decode("utf-8-sig"))
        if (
            any(meta.get(k) for k in ("private", "draft", "unlisted", "noindex"))
            or meta.get("visibility", "public") != "public"
            or meta.get("published") is False
        ):
            continue
        available[path] = (
            entry,
            data,
            body,
            datetime.fromtimestamp(src.stat().st_mtime, timezone.utc)
            .date()
            .isoformat(),
        )
    for path, (entry, data, body, date) in available.items():
        slug = SOURCES[path]
        title, content = markdown(body, path, entry.get("title") or slug, available)
        raw = "/" + quote(path) + "?format=raw"
        entry.update(
            canonical_url=ORIGIN + route(slug), raw_url=ORIGIN + raw, title=title
        )
        docs[slug] = (title, raw)
        pages[slug] = page(slug, title, content, raw, sha256(data).hexdigest(), date)
    for records in (manifest, posts):
        records[:] = [
            x
            for x in records
            if listed(x)
            and (
                (x.get("href") or x.get("file") or "").lstrip("/") not in SOURCES
                or x.get("raw_url")
            )
        ]
        for x in records:
            if "related" in x:
                x["related"] = [z for z in x["related"] if listed(z)]
    for item in manifest + posts:
        for related in item.get("related", []):
            target = related.get("file", "").lstrip("/")
            if target in available:
                related["canonical_url"] = ORIGIN + route(SOURCES[target])
    for path, (entry, *_) in available.items():
        if path.startswith("knowledge/"):
            slug = SOURCES[path]
            manifest.append(
                dict(
                    href=route(slug)[1:],
                    title=entry["title"],
                    canonical_url=entry["canonical_url"],
                    dir="documents",
                    name=slug + ".html",
                    ext="html",
                    size=len(pages[slug].encode()),
                    knowledge_reader=True,
                )
            )
    manifest[:] = [x for x in manifest if x["href"] != "documents/index.html"]
    for slug, title in {"": "Public archive", **GUIDES}.items():
        href = route(slug)[1:] or "documents/"
        manifest.append(
            dict(
                href=href + ("" if slug else "index.html"),
                name=slug + ".html" if slug else "index.html",
                dir="documents",
                ext="html",
                canonical_url=ORIGIN + route(slug),
                title=title,
                size=0,
            )
        )

    def add(slug, body, src=""):
        pages[slug] = page(slug, GUIDES[slug], body, src)

    pdf = "davedot/assets/ppt-previews/Dave Dot.pdf"
    if not approved_file(root / pdf):
        raise ValueError("Unexpected slide location")
    slide = (root / pdf).read_bytes()
    revision = sha256(slide).hexdigest()
    caption = "<p>The published slide has changed. A new visual description is pending review.</p>"
    if revision == "23e57c63edfede9d6e98ecda1ce4bcaac4a636d785b2e1374b354cbcd5b88b2c":
        caption = """<p>Visible text on the single slide reads <strong>DAVE DOT</strong>.</p>
        <img src="/davedot/assets/ppt-thumbs/Dave%20Dot.png" alt="Dave Dot title slide with a black sphere in a blue galaxy">
        <p>Silver letters sit on a dark rectangle below a black sphere. Blue rings surround the sphere against a star field. A bright point of light separates the two words. The PDF stores the slide as one image without a searchable text layer.</p>"""
    pages["dave-dot"] = page(
        "dave-dot",
        GUIDES["dave-dot"],
        caption
        + '<p><a href="/davedot/assets/ppt-previews/dave-dot.pdf">Same PDF with a short filename</a> · <a href="/documents/davedot-provenance.html">Archive history</a></p>',
        "/" + quote(pdf),
        revision,
        datetime.fromtimestamp((root / pdf).stat().st_mtime, timezone.utc)
        .date()
        .isoformat(),
    )
    add(
        "state-health",
        """<p>The public state service answers a read-only health request. The response describes that service at request time. It cannot establish that chat, retrieval or speech is working. This page contains no live status or private diagnostics.</p><pre><code>GET /api/state/health HTTP/1.1
Host: sol.system42.one
Accept: application/json</code></pre><p>Check the HTTP status, response type and reported service state separately. A successful HEAD response contains no JSON body. See <a href="/documents/capabilities.html#solStateHealth">solStateHealth</a> for the browser operation.</p>""",
        "/api/state/health",
    )
    for slug, path in [
        ("chat-api", "chat-openapi.json"),
        ("knowledge-api", "knowledge-openapi.json"),
        ("capabilities", "assets/sol-root-api.json"),
        ("dosbox", "generated/dosbox/manifest.json"),
    ]:
        if not approved_file(root / path):
            raise ValueError("Unexpected contract location")
        obj = json.loads((root / path).read_text())
        if slug == "dosbox":
            html = "<p>Core files load at startup. Stream files arrive later. Sizes below are bytes.</p>"
            for phase, group in obj["phases"].items():
                html += f'<h2>{e(phase)} · {len(group["files"])} files</h2><table><thead><tr><th scope="col">Drive path</th><th scope="col">Bytes</th></tr></thead><tbody>'
                html += (
                    "".join(
                        f'<tr><td>{e(f["path"])}</td><td>{int(f["size"])}</td></tr>'
                        for f in group["files"]
                    )
                    + "</tbody></table>"
                )
        else:
            html = (
                capabilities(
                    obj, json.loads((root / "chat-openapi.json").read_text())["paths"]
                )
                if slug == "capabilities"
                else api(obj)
            )
        add(slug, html, "/" + path)
    programs = ""
    for name, path, desc, ref in PROGRAMS:
        programs += f'<h2>{e(name)}</h2><p>{e(desc)}</p><p>{link(path,"Open "+name)} · {link(ref,"Related material for "+name)}</p>'
        if "Clippy" in name:
            programs += '<img src="/assets/sol98-showcase/sol98-guest-chat-clippy.png" alt="Chat window and Clippy in a Windows 98 guest">'
    add("programs", programs)
    add(
        "knowledge",
        catalog(
            [
                (p["canonical_url"], p.get("title"))
                for p in posts
                if p.get("canonical_url")
            ]
        ),
        "/knowledge-index.json",
    )
    entries = {u: "" for u, _ in urls()}
    for item in manifest:
        if item.get("canonical_url") in entries:
            entries[item["canonical_url"]] = item.get("title")
    add(
        "resources",
        "<p>Use Find in your browser to search public page titles and documents. For the full file inventory use the source link below.</p>"
        + catalog(entries.items()),
        "/site-index.json",
    )
    add("site-map", catalog([(u, "") for u in entries]), "/sitemap.xml")
    reading = (
        "<ol>"
        + "".join(
            "<li>" + link(route(s), title) + "</li>"
            for s, title in [*((s, t) for s, (t, r) in docs.items()), *GUIDES.items()]
            if s != "research"
        )
        + "</ol>"
    )
    add(
        "research",
        "<p>Each link opens a self-contained HTML reading copy. Use individual URLs when importing documents. Compare the final paragraph and section headings with each import.</p>"
        + reading,
    )
    body = "<p>Browse without scripts, cookies or a desktop session. Use Find to locate a title.</p><h2>Directories and guides</h2><ul>"
    body += (
        "".join("<li>" + link(route(s), t) + "</li>" for s, t in GUIDES.items())
        + "</ul>"
    )
    for label, prefixes in [
        ("Writing and knowledge", ("posts/", "knowledge/", "sol37/", "video/")),
        ("Software and distributions", ("downloads/",)),
        ("Archive and system", ()),
    ]:
        items = []
        for path in list(available):
            if not prefixes or path.startswith(prefixes):
                s = SOURCES[path]
                t, r = docs[s]
                items.append(
                    "<li>"
                    + link(route(s), t)
                    + " · "
                    + link(r, "Raw Markdown for " + s)
                    + "</li>"
                )
                del available[path]
        if items:
            body += "<h2>" + label + "</h2><ul>" + "".join(items) + "</ul>"
    body += '<p><a href="/site-server.html">Site server</a> · <a href="/privacy.html">Privacy</a> · <a href="/projects/">Projects</a> · <a href="/root-capabilities.html">Root capabilities</a></p>'
    pages[""] = page("", "SOL-37 public archive", body)
    for x in manifest:
        if x.get("dir") == "documents" and x["name"].removesuffix(".html") in {
            *GUIDES,
            "index",
        }:
            x["size"] = len(
                pages["" if x["name"] == "index.html" else x["name"][:-5]].encode()
            )
    return pages


def publish(base, pages):
    """Swap complete generations. A removed source cannot leave a stale file behind."""
    base.mkdir(parents=True, exist_ok=True)
    current = base / "current"
    previous = base / "previous"
    stage = Path(tempfile.mkdtemp(prefix="edition-", dir=base))
    try:
        directory = stage / "documents"
        directory.mkdir()
        for slug, body in pages.items():
            if not re.fullmatch("[a-z0-9-]+", slug or "index"):
                raise ValueError("invalid slug")
            (directory / ((slug or "index") + ".html")).write_text(
                body, encoding="utf-8"
            )
        old = previous.resolve() if previous.is_symlink() else None
        if current.is_symlink():
            (stage / "prior").symlink_to(current.resolve())
            (stage / "prior").replace(previous)
        (stage / "next").symlink_to(stage.resolve())
        (stage / "next").replace(current)
        if (
            old
            and old.parent == base.resolve()
            and old.name.startswith("edition-")
            and old != previous.resolve()
        ):
            shutil.rmtree(old, ignore_errors=True)
    finally:
        if current.resolve() != stage.resolve():
            shutil.rmtree(stage, ignore_errors=True)
