#!/usr/bin/env bash
# vendor/kordoc(외부 엔진, MIT) 설치·빌드 + Python SDK 연결. 저장소를 새로 받은 PC 에서 한 번 실행한다.
# 설치 스크립트(postinstall 등)는 실행하지 않고, OCR·PDF 엔진 같은 선택 의존성은 받지 않는다(우리는 hwp 만 쓴다).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/vendor/kordoc"
npm ci --omit=optional --ignore-scripts --no-audit --no-fund
# 빌드 도구 rollup 의 Windows 네이티브 바이너리는 선택 의존성이라 따로 넣는다.
ROLLUP_VER="$(node -p "require('./node_modules/rollup/package.json').version")"
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) npm i --no-save --ignore-scripts --no-audit --no-fund "@rollup/rollup-win32-x64-msvc@${ROLLUP_VER}" ;;
esac
npm run build
node dist/cli.js --version
cd "$ROOT"
PY="$ROOT/../.venv/Scripts/python"; [ -x "$PY" ] || PY="$ROOT/../.venv/bin/python"
"$PY" -m pip install -q -e vendor/kordoc/sdk/python
echo "kordoc 준비 완료: vendor/kordoc/dist/cli.js"
