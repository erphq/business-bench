#!/bin/bash
# Install from a reviewed checkout. No hooks or scripts from future artifacts run here.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
root="$HOME/Library/Application Support/BusinessBench"
label=org.businessbench.release
plist="$HOME/Library/LaunchAgents/$label.plist"
export PATH="/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
for tool in python3.12 node gh bun; do command -v "$tool" >/dev/null; done
mkdir -p "$root" "$HOME/Library/LaunchAgents"
cp ops/release.py ops/verify-live.mjs wrangler.jsonc package.json bun.lock "$root/"
cd "$root"
bun install --frozen-lockfile --ignore-scripts
python3.12 - "$root" "$label" "$plist" <<'PY'
import os, plistlib, sys
root, label, path = sys.argv[1:]
with open(path, "wb") as f:
    plistlib.dump(dict(
        Label=label, ProgramArguments=[sys.executable, "-I", "-u", root + "/release.py"],
        WorkingDirectory=root, RunAtLoad=True, StartInterval=60,
        EnvironmentVariables=dict(PATH=os.environ["PATH"], WRANGLER_SEND_METRICS="false",
                                  GH_PROMPT_DISABLED="1", CI="true", NO_COLOR="1"),
        StandardOutPath=root + "/release.log", StandardErrorPath=root + "/errors.log",
    ), f)
PY
plutil -lint "$plist"
launchctl bootstrap "gui/$(id -u)" "$plist"
