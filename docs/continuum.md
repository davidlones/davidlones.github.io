# SOL Continuum

The Pages clock opens a reconstruction over the current desktop. Close it to return to the same running windows. Use UTC dates, commit prefixes, or a pair of dates via `?time=2026-10-04`, `?revision=f954a6a` or `?compare=2026-10-04,2026-12-18`. A selected date uses the last retained source through that day. The June transition screen has no desktop. A missing article means there is no retained copy at that revision.

## Evidence

The catalog uses full Git history. Each recorded manifest maps reviewed relative paths to Git blob IDs. The preview reconstructs icon labels and available embedded artwork on a responsive grid, or extracts the Generation 001 article text. Layout, applications and backend behavior are not replayed. New labels are relative to the preceding retained source. Frames use opaque origins, no sandbox allowances, escaped text and a deny-by-default CSP. No historical programs are executed. Deployment matches use desktop blob equality only. A deployment record alone says nothing about success. A future speculative renderer must use a separate store, explicit opt-in and visible attribution. The recorded catalog rejects synthetic modes.

Refresh the public deployment record fixture in a branch after review. The current deployment only exists after the build completes.

```sh
gh api --paginate 'repos/davidlones/davidlones.github.io/deployments?per_page=100' --jq '.[] | select(.environment=="github-pages") | [.id,.sha,.created_at,.environment] | @tsv' > config/deployments.tsv
```

## Build and verify

Use a full checkout, Node 22 and Python 3.12. Install the pinned Python packages from pages.yml and Chromium. Run npm ci --ignore-scripts and the workflow tests, then run the following.

```sh
python3 tools/build_pages.py
python3 tools/verify_pages.py
python3 tools/browser_continuum.py
```

For post-deploy testing set PAGES_TEST_ORIGIN to the HTTPS Pages origin without a trailing slash. The test blocks other hosts. Screenshots in output are for review. The service directory marks live entry points. Retained articles can have service-dependent controls. The inventory lists build outputs except itself. Use tools/continuum_audit.py with a saved primary sitemap and a private JSONL of [path, status] observations to classify additional paths. Keep those reports outside Git.

## Source boundary

Only public-files.json files are eligible for ordinary site sync. The separate pages_only field pins reviewed supplements and derivatives by SHA-256. Never deploy the generated tree to the primary. Exclusions apply to both current and legacy paths. The 240-pixel previews intentionally omit fine desktop detail. Source links still reach the original images. React and ReactDOM ship with their MIT notices. Build-time esbuild compiles the reviewed Star Map JSX. No vendor network is needed to view the map.

Run site_sync.py inventory before considering changes. On a trusted private workstation, continuum_sources.py accepts an offline manifest and independently pinned generation digest. It joins only approved paths, carries conflicts and never copies candidates automatically. Use resolve with a verified read-only view root, candidate path and approved hash. Only exact unambiguous matches qualify. Never put manifests, candidate lists, access materials or evidence into Git. Review derivative outputs individually before pinning.

## Rollback

Keep the prior verified commit and artifact digest. To remove the navigator independently, run the Pages workflow manually on main with fallback enabled. This removes the historical catalog, projections and clock integration while keeping the privacy filters and document recovery. Re-run without fallback to restore the navigator. For a rehearsal export CONTINUUM_FALLBACK=true before building, verifying and testing. For later releases use a revert PR against the last privacy-reviewed Continuum release. Require the same artifact and browser gates on the candidate before merging. Never redeploy pre-filter legacy artifacts or reset main.
