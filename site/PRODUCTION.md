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

## Automatic releases

Every push to main builds the site on a macOS 26 Arm runner to match the original chart renderer. The Site workflow publishes a 14-day artifact containing the bundled Worker, static assets, configuration and expected response hashes. Pull requests and manual workflow runs cannot publish production artifacts.

A launchd agent on the signed-in release Mac checks the current main SHA once per minute. It waits for the main push build, benchmark verification, three CodeQL analyses and all other reported checks and commit statuses to succeed. It validates the GitHub artifact digest, approved Worker configuration and complete route list. It rechecks main and the gates after upload, then directs 100% of traffic to that Worker version. The agent uses the installed GitHub CLI and Wrangler sessions. No Cloudflare secret is stored in GitHub. Sleep, logout, loss of network or expired CLI authentication can delay releases.

[Production deployments](https://github.com/erphq/business-bench/deployments/production) record the SHA, result and Worker version. Success requires matching status and SHA-256 on every public route, at least 678 including the intentional 404. Failed routes get bounded retries during propagation. On failure the agent reports the error and retries after ten minutes. It does not automatically roll back or re-promote a version after a manual rollback. Review the logs and current deployment before using Wrangler to roll back.

### Operator setup

On one Apple Silicon Mac with Homebrew Python 3.12, Bun, Node, authenticated gh and Wrangler, run the following from a reviewed checkout in `site/`. The GitHub account needs repository read, artifact download and deployment write access. Wrangler needs Worker version access on the project account.

```sh
python3 ops/test_release.py
bash ops/install.sh
launchctl print "gui/$(id -u)/org.businessbench.release"
```

The private installation in `~/Library/Application Support/BusinessBench` holds the pinned tooling, `state.json`, `release.log` and `errors.log`. Downloaded code is never executed locally. For operator script or Worker configuration changes, review the diff and wait for active releases to finish. Stop with `launchctl bootout "gui/$(id -u)/org.businessbench.release"` and rerun the installer. Domain changes require separate review. To recover an expired artifact, rerun the original main push Site workflow.
