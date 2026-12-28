#!/usr/bin/env bash
# Run one disposable, subscription-backed workspace attempt. No user config or web tools.
set -eu
umask 077
WS=$1; PROMPT_FILE=$2; OUT=$3
cd "$WS"
exec "${CODEX_BIN:-codex}" exec --ephemeral --ignore-user-config --no-read-memories \
    --skip-git-repo-check --no-subagents --web-search disabled --sandbox workspace-write \
    -c 'approval_policy="never"' -c 'sandbox_workspace_write.network_access=false' \
    -c 'features.apps=false' -c 'shell_environment_policy.inherit="core"' \
    --effort medium -m "${BB_CODEX_MODEL:-gpt-6-sol}" \
    --json -o "$OUT/last_message.txt" - <"$PROMPT_FILE" >"$OUT/codex_events.jsonl"
