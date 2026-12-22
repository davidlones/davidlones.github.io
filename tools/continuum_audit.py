"""Private stdout report. Compare saved public sitemap/probes to an offline build."""

from collections import Counter
import json
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit, urljoin
from xml.etree import ElementTree
from bs4 import BeautifulSoup
from continuum import POLICY, BASE, ROOT
from site_sync import files, digest


def audit(sitemap, probes):
    inventory = json.loads((BASE / "inventory.json").read_text())
    observed = {p[0]: p[1] for p in map(json.loads, probes.read_text().splitlines())}
    paths = {
        urlsplit(loc.text).path
        for loc in ElementTree.parse(sitemap).findall(".//{*}loc")
    }
    routes, external, navigation = {}, set(), Counter()
    for name in files():
        if (
            not name.endswith(".html")
            or name not in inventory
            or name in POLICY["live_only"]
        ):
            continue
        doc = BeautifulSoup((ROOT / "_site" / name).read_text(), "html.parser")
        for tag in doc.select("a[href],img[src],script[src],link[href],source[src]"):
            v = tag.get("href", tag.get("src"))
            if not v or v.startswith(("data:", "#", "javascript:")):
                continue
            u = urlsplit(urljoin("https://davidlones.github.io/" + name, v))
            if u.hostname == "sol.system42.one":
                external.add(u.path)
            if tag.name == "a":
                navigation[
                    "local" if u.hostname == "davidlones.github.io" else "external"
                ] += 1
    for path in sorted(paths):
        name = unquote(path.lstrip("/"))
        if name not in inventory:
            name = name.rstrip("/") + ("/" if name else "") + "index.html"
        row = inventory.get(name)
        if row:
            status = row["status"]
        elif unquote(path.lstrip("/")) in POLICY["exclude"]:
            status = "intentionally excluded"
        elif observed.get(path) == 404:
            status = "missing"
        elif path in external:
            status = "externally referenced"
        else:
            status = "pending review"
        routes[path] = dict(
            primary=observed.get(path),
            status=status,
            retained=bool(
                row and (row.get("documentPreserved") or status != "service-dependent")
            ),
        )
    return dict(
        routes=routes,
        counts=Counter(r["status"] for r in routes.values()),
        navigation=navigation,
        external=sorted(external),
        excluded=POLICY["exclude"],
    )


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
