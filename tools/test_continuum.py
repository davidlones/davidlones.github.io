import json
from pathlib import Path
import tempfile
import unittest
from continuum_sources import candidates, resolve, digest


class Sources(unittest.TestCase):
    def test_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = b"approved"
            key = digest(data)
            (root / "file").write_bytes(data)
            self.assertEqual(resolve(root, "file", key), data)
            (root / "alias").symlink_to(root)
            for name in ["alias/file", "../file", "/file", ".env"]:
                with self.assertRaises(ValueError):
                    resolve(root, name, key)
            with self.assertRaises(ValueError):
                resolve(root, "file", "0" * 64)
            manifest = root / "manifest"
            manifest.write_text(
                json.dumps(
                    dict(
                        views={
                            "historical": {"www/file": [key, 8, 1, "original"]},
                            "current": {},
                        },
                        conflicts=["www/file"],
                    )
                )
            )
            with self.assertRaises(ValueError):
                list(candidates(manifest, "bad", {}))
            options = list(
                candidates(manifest, digest(manifest.read_bytes()), {"file": key})
            )
            self.assertFalse(options[0]["eligible"])
            self.assertEqual(len(options), 1)
