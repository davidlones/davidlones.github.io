"""Offline review and staging helpers. No live writes or automatic enrollment."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from site_sync import ROOT, files, digest, SECRET

POLICY = json.loads((ROOT / "config/continuum.json").read_text())


def ordinary(root, name):
    if (
        not name
        or Path(name).is_absolute()
        or any(x.startswith(".") or not x for x in name.split("/"))
    ):
        raise ValueError("Unsafe relative source")
    path = root
    for part in Path(name).parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("Link forbidden")
    if not path.is_file():
        raise FileNotFoundError(name)
    return path


def resolve(root, name, expected):
    path = ordinary(root.resolve(strict=True), name)
    if path.stat().st_size > POLICY["asset_bytes"]:
        raise ValueError("Oversize source")
    data = path.read_bytes()
    if digest(data) != expected or SECRET.search(data):
        raise ValueError("Review required")
    return data


def candidates(manifest, generation, expected):
    data = manifest.read_bytes()
    if digest(data) != generation:
        raise ValueError("Unverified generation")
    m = json.loads(data)
    for view in ["historical", "current"]:
        for path, (sha, size, stamp, kind) in m["views"][view].items():
            name = re.split(r"(?:^|/)(?:www|site)/", path)[-1]
            if name not in expected:
                continue
            conflict = path in m["conflicts"]
            yield dict(
                view=view,
                generation=generation,
                path=path,
                name=name,
                sha256=sha,
                size=size,
                stamp=stamp,
                kind=kind,
                conflict=conflict,
                eligible=sha == expected[name] and not conflict,
            )


def derivative(source, output):
    if output.exists() or output.is_symlink():
        raise ValueError("Fresh output required")
    if output.suffix == ".webp":
        from PIL import Image

        with Image.open(source) as img:
            img.thumbnail((POLICY["image_width"], POLICY["image_width"]))
            img.convert("RGB").save(output, quality=POLICY["webp_quality"])
    elif output.suffix in (".mp4", ".mp3"):
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-n",
                "-protocol_whitelist",
                "file",
                "-i",
                str(source),
                "-t",
                str(POLICY["preview_seconds"]),
                "-map_metadata",
                "-1",
                "-threads",
                "1",
                *(
                    ["-vn"]
                    if output.suffix == ".mp3"
                    else ["-vf", "scale=min(640\\,iw):-2"]
                ),
                str(output),
            ],
            check=True,
        )
    else:
        raise ValueError("Unknown derivative type")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    cli.add_argument("generation")
    args = cli.parse_args()
    expected = {n: digest(ordinary(ROOT / "site", n).read_bytes()) for n in files()}
    print(json.dumps(list(candidates(args.manifest, args.generation, expected))))
