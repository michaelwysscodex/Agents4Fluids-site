#!/usr/bin/env bash
# Run from api/. This smoke test uses the same Wrangler version and flags as deployment.
set -euo pipefail
export WRANGLER_SEND_METRICS=false
setsid npx --yes wrangler@4.177.0 dev worker.runtime.mjs --local --ip 127.0.0.1 --port 8927 --show-interactive-dev-session=false &
pid=$!
trap 'kill -- -"$pid" 2>/dev/null || true' EXIT
for attempt in {1..30}; do
  kill -0 "$pid"
  if result=$(curl --max-time 4 -s http://127.0.0.1:8927/); then
    [[ "$result" == '{"ok":true}' ]] || { echo 'Local Worker submission failed'; exit 1; }
    echo 'Local Worker submission passed'
    exit 0
  fi
  sleep 1
done
echo 'Local Worker did not start'
exit 1
