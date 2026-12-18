import tempfile, unittest
from pathlib import Path

try:
    import archive_readers as ar
except ModuleNotFoundError as exc:
    if exc.name not in ("markdown_it", "bs4"):
        raise
    ar = None


@unittest.skipUnless(ar, "Install markdown-it-py and beautifulsoup4 for archive builds")
class Readers(unittest.TestCase):
    def test_safe_markup(self):
        title, body = ar.markdown(
            """# Note
## A
## A
[one](../README.md) ![map](images/map.png)
<script>bad()</script>
[bad](javascript:bad)

|X|Y|
|-|-|
|1|2|

> quote

```
a < b
```
""",
            "posts/note.md",
            "Fallback",
            {"README.md"},
        )
        self.assertEqual(title, "Note")
        for fragment in (
            'id="a"',
            'id="a-1"',
            'href="/documents/site-server-readme.html"',
            'src="/posts/images/map.png"',
            "<table>",
            "<blockquote>",
            "<pre><code>",
            "a &lt; b",
        ):
            self.assertIn(fragment, body)
        self.assertNotIn("<script>", body)
        self.assertNotIn('href="javascript', body)

    def test_archived_citations(self):
        _, body = ar.markdown(
            "[](#2020)\n\n### Footer / References", "posts/2025.md", "Timeline", {}
        )
        self.assertIn('href="#footer--references"', body)
        self.assertIn(">Timeline references for 2020</a>", body)

    def test_boundary(self):
        for path in ["draft.md", "docs/README.md", "share/note.html"]:
            self.assertFalse(ar.listed(dict(href=path)))
        for key in ("private", "unlisted", "draft"):
            self.assertFalse(ar.listed({"href": "README.md", key: True}))
        self.assertEqual(len(ar.SOURCES), len(set(ar.SOURCES.values())))
        self.assertFalse(set(ar.GUIDES) & set(ar.SOURCES.values()))

    def test_atomic_swap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ar.publish(root, {"": "index", "old": "old"})
            ar.publish(root, {"": "current"})
            self.assertFalse((root / "current/documents/old.html").exists())
            self.assertEqual((root / "previous/documents/old.html").read_text(), "old")
            with self.assertRaises(ValueError):
                ar.publish(root, {"../bad": "bad"})
            self.assertEqual(
                (root / "current/documents/index.html").read_text(), "current"
            )
