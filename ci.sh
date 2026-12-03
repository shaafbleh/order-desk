#!/usr/bin/env bash
# Order Desk continuous integration: the same steps as .github/workflows/ci.yml, runnable on any machine.
#   1 type-check both front ends (strict TypeScript; React + TypeScript)
#   2 the committed builds are exactly what their sources make now (tsc output; esbuild bundle)
#   3 the fixed build passes every suite, the browser suite under both front ends
#   4 the faulty build fails exactly its planted-defect guards, under both front ends
#   4b the FastAPI server passes the same API, database and tools suites (and its faulty build fails exactly the guards)
#   5 a written summary in ci-result.json
# Needs: Python 3.12 with pytest, httpx and playwright (chromium), tsc, and `npm ci` in app/orderdesk/web-react
# (run locally with TypeScript 7.0.2, pytest 9.1.1, playwright 1.62.0, React 19.3.1, esbuild 0.28.2;
# FastAPI 0.162.5, Starlette 1.10.0, pytest 9.2.0, httpx 0.28.1 in .venv-fastapi).
set -u
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
ok=1
step() { printf '\n== %s\n' "$1"; }
REACT=app/orderdesk/web-react
BUNDLE_ARGS=(src/main.tsx --bundle --minify --format=iife --target=es2020 --legal-comments=none '--define:process.env.NODE_ENV="production"' --log-level=warning)

step "1 type-check both front ends"
tsc -p app/orderdesk/web/tsconfig.json --noEmit && echo "plain front end: 0 type errors" || ok=0
(cd "$REACT" && tsc -p tsconfig.json --noEmit) && echo "React front end: 0 type errors" || ok=0

step "2 the committed builds match their sources"
tmp="$(mktemp -d)"
tsc -p app/orderdesk/web/tsconfig.json --outDir "$tmp" && cmp -s "$tmp/orderdesk.js" app/orderdesk/web/orderdesk.js \
  && echo "orderdesk.js is up to date" || { echo "orderdesk.js differs from what tsc makes now"; ok=0; }
(cd "$REACT" && npx --no-install esbuild "${BUNDLE_ARGS[@]}" --outfile="$tmp/react.js") && cmp -s "$tmp/react.js" "$REACT/dist/orderdesk-react.js" \
  && echo "orderdesk-react.js is up to date" || { echo "the React bundle differs from what esbuild makes now"; ok=0; }
rm -rf "$tmp"

step "3 fixed build (rc2): every suite passes"
ORDERDESK_BUILD=rc2 "$PY" -I -B -m pytest -q -p no:cacheprovider tests/api tests/db tests/tools tests/ui || ok=0
ORDERDESK_UI=react ORDERDESK_BUILD=rc2 "$PY" -I -B -m pytest -q -p no:cacheprovider tests/ui || ok=0

rc1_guards() {   # $1: front end. The faulty build must fail exactly PROOF.json's rc1 lists plus the browser tests marked defect.
  ORDERDESK_UI="$1" ORDERDESK_BUILD=rc1 "$PY" -I -B -m pytest -q -rfE -p no:cacheprovider tests/api tests/db tests/ui > .ci-rc1.txt 2>&1
  "$PY" -I -B -m pytest --collect-only -q -p no:cacheprovider -m defect tests/ui 2>/dev/null | grep "::" > .ci-ui-guards.txt
  grep -E '^(FAILED|ERROR) ' .ci-rc1.txt | sed 's/ - .*//; s/^FAILED //; s/^ERROR //' | sort > .ci-rc1-failed.txt
  "$PY" -I -B - "$1" <<'EOF'
import json, sys
from pathlib import Path
proof = json.loads(Path('PROOF.json').read_text(encoding='utf-8'))
expected = set(Path('.ci-ui-guards.txt').read_text().split())        # the browser guards: tests marked defect
for name, run in proof['runs'].items():
    if name.startswith('rc1-'):
        expected |= set(run.get('failed_tests', []))
got = set(Path('.ci-rc1-failed.txt').read_text().split())
norm = lambda s: {x.replace('/', '.').replace('.py::', '::').removeprefix('tests.') for x in s}
missing, extra = sorted(norm(expected) - norm(got)), sorted(norm(got) - norm(expected))
print('%s front end: %d guards failed as expected' % (sys.argv[1], len(got)) if not missing and not extra
      else '%s front end: unexpected: missing %s extra %s' % (sys.argv[1], missing, extra))
sys.exit(0 if not missing and not extra else 1)
EOF
  local rc=$?
  rm -f .ci-rc1.txt .ci-rc1-failed.txt .ci-ui-guards.txt
  return $rc
}

step "4 faulty build (rc1): exactly the planted-defect guards fail"
rc1_guards plain || ok=0
rc1_guards react || ok=0

step "4b FastAPI server: the same API, database and tools suites"
FA="${FASTAPI_PYTHON:-.venv-fastapi/bin/python}"
if [ -x "$FA" ]; then
  ORDERDESK_SERVER=fastapi ORDERDESK_BUILD=rc2 "$FA" -I -B -m pytest -q -p no:cacheprovider tests/api tests/db tests/tools || ok=0
  ORDERDESK_SERVER=fastapi ORDERDESK_BUILD=rc1 "$FA" -I -B -m pytest -q -rfE -p no:cacheprovider tests/api tests/db tests/tools > .ci-fa.txt 2>&1
  grep -E '^(FAILED|ERROR) ' .ci-fa.txt | sed 's/ - .*//; s/^FAILED //; s/^ERROR //' | sort > .ci-fa-failed.txt
  "$PY" -I -B - <<'EOF2' || ok=0
import json, sys
from pathlib import Path
proof = json.loads(Path('PROOF.json').read_text(encoding='utf-8'))
expected = set(proof['runs']['rc1-api']['failed_tests']) | set(proof['runs']['rc1-db']['failed_tests'])
got = set(Path('.ci-fa-failed.txt').read_text().split())
norm = lambda s: {x.replace('/', '.').replace('.py::', '::').removeprefix('tests.') for x in s}
missing, extra = sorted(norm(expected) - norm(got)), sorted(norm(got) - norm(expected))
print('FastAPI server: %d guards failed as expected' % len(got) if not missing and not extra else 'FastAPI server: unexpected: missing %s extra %s' % (missing, extra))
sys.exit(0 if not missing and not extra else 1)
EOF2
  rm -f .ci-fa.txt .ci-fa-failed.txt
else
  echo "FastAPI environment missing: python3 -m venv .venv-fastapi && .venv-fastapi/bin/pip install fastapi==0.162.5 pytest==9.2.0 httpx==0.28.1"
  ok=0
fi

step "5 result"
printf '{"ok": %s, "at_utc": "%s"}\n' "$([ $ok = 1 ] && echo true || echo false)" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee ci-result.json
[ $ok = 1 ]
