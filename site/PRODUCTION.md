# Reproducing the December 2026 site

The December 17 Cloudflare deployment named revision `f2d9788`. Its source was unavailable in GitHub. The layout, study components and routes in this tree were reconstructed against the public HTML, styles and scripts. The December 30 Worker adds the research sections, archive and RSS at request time. Keep those sections out of the static HTML.

The 14 comparison articles in `src/content/areas` preserve the published editorial content. Their scope attributes correspond to the recovered styles. The article markers separate the introduction, results table and share control. The underlying study drives the comparisons, scores, interactive charts and attempt tables. Review the surrounding prose and highlights when publishing a new study.

From `site/`, install the pinned dependencies and run the following with Bun and Python 3.12 with PyYAML available.

```sh
bun install --frozen-lockfile
python3 scripts/export_tasks.py --check
bun test
bun run check
bun run build
bun run verify
bun run wrangler deploy --dry-run
bun scripts/compare-production.mjs
```

The last command makes public GET requests. It compares every built public file and the two Worker-only endpoints by HTTP status and exact body bytes, including the two transformed pages. Use it to check parity with an existing deployment. Intentional changes will produce differences. Also inspect the Worker deployment, custom domains, routing, `_headers` and `_redirects` separately. Astro can change stylesheet order when component imports change.
