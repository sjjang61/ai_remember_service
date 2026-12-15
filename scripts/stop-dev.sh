#!/bin/sh
# make dev 로 띄운 이 프로젝트의 API·워커·프론트 프로세스만 종료한다.
# 다른 프로젝트가 같은 명령(uvicorn, vite)을 써도 건드리지 않도록 경로·작업 디렉터리로 구분한다.
set -u
ROOT=$(cd "$(dirname "$0")/.." && pwd)
API_PORT=${API_PORT:-8100}

pids=""
# 1) 이 프로젝트 가상환경·node_modules 로 실행된 프로세스 (uvicorn, celery 및 하위 워커, vite)
for pattern in "$ROOT/backend/.venv/bin/" "$ROOT/frontend/node_modules/"; do
  pids="$pids $(pgrep -f "$pattern" || true)"
done
# 2) API 포트를 붙잡은 프로세스 중 작업 디렉터리가 이 프로젝트인 것 (uvicorn 리로더의 하위 프로세스 등)
for pid in $(lsof -tiTCP:"$API_PORT" -sTCP:LISTEN 2>/dev/null); do
  cwd=$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p')
  case "$cwd" in "$ROOT"*) pids="$pids $pid" ;; esac
done

pids=$(echo $pids | tr ' ' '\n' | grep -v "^$$\$" | sort -u | tr '\n' ' ')
if [ -z "${pids# }" ]; then
  echo "실행 중인 개발 서버가 없습니다."
  exit 0
fi
echo "종료: $pids"
kill $pids 2>/dev/null || true
# 정상 종료를 최대 5초 기다리고, 남은 프로세스만 강제 종료
for _ in 1 2 3 4 5; do
  alive=""
  for p in $pids; do kill -0 "$p" 2>/dev/null && alive="$alive $p"; done
  [ -z "$alive" ] && { echo "모두 종료했습니다."; exit 0; }
  sleep 1
done
echo "응답하지 않아 강제 종료: $alive"
kill -9 $alive 2>/dev/null || true
