# Reading SOL-37 outside the desktop

Start at [Documents](https://sol.system42.one/documents/), the [research list](https://sol.system42.one/documents/research.html) or the [compatible interface](https://sol.system42.one/legacy.html). The first two require no scripts, login or cookies. Use browser Find on the directory and ordinary links on the site map. Current TLS requirements apply to all clients.

## Publishing

The main site's existing snapshot process imports tools/archive_readers.py. Install that module alongside the indexer with Python 3.10+, markdown-it-py and beautifulsoup4. Keep server configuration and runtime data outside this public repository. Pages mirrors the reviewed front end and links to the live archive.

1. Review each proposed public document, including its links, provenance and publication rights. Add its exact source path and a stable lowercase slug to SOURCES. Keep the original path working. The build checks the publication flags and approved storage locations. It never scans for additional documents to publish.
2. Pass the reviewed site and knowledge records, front matter parser, sitemap URL callback and allowed roots to build. It updates reader and raw links in the records and returns complete HTML. The original file and desktop targets remain available. Generated contracts use the public OpenAPI and root browser catalog. Rebuild those upstream definitions before publishing contract changes.
3. Use publish on a dedicated output directory. Serve current/documents under /documents/ as inline UTF-8 HTML without directory listing. Keep previous outside the web root. Disable shared caching for negotiated Markdown, vary on Accept and User-Agent, and point canonical headers at the stable reader. Use the original Markdown URL with ?format=raw for source bytes.
4. Rebuild site and knowledge manifests, crawl index, XML and HTML maps and llms.txt in the same refresh. Check anchors and count unique reader targets. For rollback restore the saved server integration, regenerate indexes and redeploy the prior reviewed front end. Avoid restoring older document contents over later editorial changes.

## Verification

Install requests and lxml alongside the build dependencies. Use an empty results directory. The checks make read-only public requests. The delivery check requires curl and a local copy of the built documents.

```sh
python3 -m unittest discover -s tools -p 'test_archive*.py'
python3 tools/check_reader_delivery.py "$DOCUMENTS" "$RESULTS"
python3 tools/check_archive.py "$RESULTS/public" --inventory "$RESULTS/inventory.json"
python3 tools/check_archive.py "$RESULTS/origin" --origin --inventory "$RESULTS/inventory.json"
```

Check every result including nonzero failure counts, extracted characters and source digests. The delivery test compares both GET variants byte for byte with local HTML, checks HEAD and records negotiated HTTP versions. The archive test covers modern, historical and generic headers. A historical user agent cannot simulate an old rendering engine.

For an external import test, record creation and update times in UTC, exact URL, reported format, status, error code and extracted text. Compare the opening paragraph, a middle table or quotation, and the final section with the HTML. Test the Dave Dot original PDF and its short alias separately from the slide description. Retain results before removing failed sources. Origin delivery alone cannot verify ingestion, reading order or assistive technology behavior.

## Boundaries

Public program guides describe runtime dependencies. The catalog does not execute tools. A listed operation can still require authorization or an unavailable service. No private MCP routes or credentials participate in the build. Missing output schemas remain identified as unknown. Static pages preserve code and diagrams as source where active execution would otherwise be necessary. Captions and transcripts still require editorial review.
