#!/usr/bin/env bash
# Retry only the existing pinned animation/voice install; pip's own HTTP
# retries do not cover git subprocess failures (including promisor fetch).
set -euo pipefail
retry_neural_install() {
  local attempt rc=1
  for attempt in 1 2 3; do
    if timeout --kill-after=5s 120s "$@"; then return 0; else rc=$?; fi
    echo "Pinned neural install attempt $attempt failed (exit $rc)" >&2
    if (( attempt < 3 )); then sleep 3; fi
  done
  return "$rc"
}
if [[ "${1:-}" == --self-test ]]; then
  work=$(mktemp -d)
  trap 'rm -rf -- "$work"' EXIT
  # Only override sleep in this test process, not the production invocation.
  sleep() { :; }
  fake='n=0; if [[ -f "$1" ]]; then read -r n < "$1"; fi; n=$((n+1)); echo "$n" > "$1"; (( n >= $2 ))'
  retry_neural_install bash -c "$fake" _ "$work/recover" 2
  [[ $(cat "$work/recover") == 2 ]]
  retry_neural_install bash -c "$fake" _ "$work/success" 1
  [[ $(cat "$work/success") == 1 ]]
  if retry_neural_install bash -c "$fake" _ "$work/fail" 4; then exit 1; fi
  [[ $(cat "$work/fail") == 3 ]]
  echo 'Bounded neural install retry: recovery, immediate success and exhaustion PASS'
else
  (( $# > 0 ))
  retry_neural_install "$@"
fi
