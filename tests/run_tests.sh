#!/usr/bin/env bash
# gitward test runner — hermetic: no network, no real GitHub, no global git
# config (the test module injects a fake HOME and a fake git identity).
set -uo pipefail
cd "$(dirname "$0")/.."

PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null 2>&1 || { echo "FAIL: python3 not found"; exit 1; }

# 1. the single file must at least compile
if ! "$PY" -m py_compile gitward; then
  echo "FAIL: gitward does not compile"
  exit 1
fi

# 2. hermetic unittest suite
out="$("$PY" -m unittest discover -s tests -p 'test_*.py' -v 2>&1)"
rc=$?

echo "$out" | tail -n 4
echo

passed="$(echo "$out" | grep -cE '\.\.\. ok$')"
failed="$(echo "$out" | grep -cE '\.\.\. (FAILED|FAIL|ERROR)$')"
echo "tests: $passed passed, $failed failed"

if [[ $rc -eq 0 && "$failed" -eq 0 ]]; then
  echo "RESULT: PASS"
  exit 0
fi
echo "RESULT: FAIL"
exit 1
