#!/usr/bin/env bash
# Claude Code subscription, one independent session per workspace. Use trusted fixtures only.
set -eu
umask 077
WS=$1; PROMPT_FILE=$2; OUT=$3
cd "$WS"
cli="${CLAUDE_BIN:-claude}"
if [ -n "${ANTHROPIC_API_KEY:-}${ANTHROPIC_AUTH_TOKEN:-}${ANTHROPIC_BASE_URL:-}${CLAUDE_CODE_USE_BEDROCK:-}${CLAUDE_CODE_USE_VERTEX:-}${CLAUDE_CODE_USE_FOUNDRY:-}" ]; then
    echo 'This adapter expects Claude subscription sign-in.' >&2
    exit 78
fi
"$cli" auth status --json | python3 -c '
import json,sys
auth=json.load(sys.stdin)
if not auth.get("loggedIn") or auth.get("authMethod") != "claude.ai":
    sys.exit("Run claude auth login --claudeai first.")
'
tools=Read,Write,Edit,Glob,Grep,Bash
exec "$cli" -p --model "${BB_CLAUDE_MODEL:-sonnet}" --effort medium \
    --output-format json --no-session-persistence --restricted \
    --strict-mcp-config --mcp-config '{"mcpServers":{}}' --disable-slash-commands \
    --tools "$tools" --allowedTools "$tools" --permission-mode dontAsk \
    --settings '{"sandbox":{"enabled":true,"failIfUnavailable":true,"allowUnsandboxedCommands":false,"network":{"allowedDomains":[]}}}' \
    <"$PROMPT_FILE" >"$OUT/claude.json"
