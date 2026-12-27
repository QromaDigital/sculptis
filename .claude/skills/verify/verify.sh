#!/bin/bash
# verify.sh: real build, web build, the test suites and the guard. Logs are in build/verify. Exits with 1 if anything fails.
here="$(cd "$(dirname "$0")" && pwd)"; cd "$here/../../.." || exit 1
. "$here/env.sh" || exit 1
logs=build/verify; mkdir -p "$logs"; bad=
step(){ name=$1; shift; s=$SECONDS
  if "$@" >"$logs/$name.log" 2>&1; then echo "ok      $name ($((SECONDS-s)) s): $(tail -1 "$logs/$name.log")"; return 0; fi
  echo "FAILED  $name ($((SECONDS-s)) s), end of $logs/$name.log:"; tail -25 "$logs/$name.log"; bad="$bad $name"; return 1; }
# Without both builds the tests would check an old program.
step build bash build.sh && step build-web bash build-web.sh || { echo "STOPPED: no tests were run"; exit 1; }
step check bash tests/check.sh
step files bash tests/files.sh
step server python tests/server.py build/sculptis.exe
step web node tests/web.mjs
for test in host discovery skill viewer glb; do step "$test" node "tests/$test.mjs"; done
step guard python bench/guard.py
git status --short
if [ -n "$bad" ]; then echo "NOT READY:$bad"; exit 1; fi
bash .claude/mcp/refresh.sh
echo "READY: every check passed"
