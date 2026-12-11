#!/usr/bin/env bash
# Called by desk_matrix.py in a fresh container. Keep the API config off the bind mount.
set -euo pipefail
: "${OPENROUTER_API_KEY:?}" "${BENCH_ROUTER_MODEL:?}" "${CACHE_BENCH_PROVIDER_ONLY:?}"
export PROTO_BENCH_HOME
PROTO_BENCH_HOME=$(mktemp -d "${TMPDIR:-/tmp}/proto.XXXXXXXX")
export PROTO_PROVIDER_TRACE_DIR="$3/proto-logs"
mkdir -p "$PROTO_BENCH_HOME/.proto" "$PROTO_PROVIDER_TRACE_DIR"
python3 - <<'PY'
import json, os
from pathlib import Path
provider = dict(enabled=True, apiKey=os.environ['OPENROUTER_API_KEY'],
                baseUrl='https://openrouter.ai/api/v1', reasoningEffort='high')
config = dict(llmProviders={'custom': provider}, selectedModel='custom::' + os.environ['BENCH_ROUTER_MODEL'],
              llm={'maxTokens': int(os.environ['PROTO_REQUEST_MAX_TOKENS'])})
(Path(os.environ['PROTO_BENCH_HOME']) / '.proto/config.json').write_text(json.dumps(config))
PY
unset OPENROUTER_API_KEY
exec "$(dirname "$0")/proto-glm.sh" "$@"
