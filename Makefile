# =============================================================================
#  「다시, 우리」 개발용 Makefile
#  사용법: make help
#
#  MySQL · Redis · MinIO 는 이미 실행 중인 공용 서버를 사용하고 (접속 정보는 루트 .env),
#  Qdrant 만 `make qdrant-up` 으로 이 프로젝트 전용 컨테이너를 띄운다.
# =============================================================================

BACKEND  := backend
FRONTEND := frontend
# API 서버 포트: 명령줄(make dev API_PORT=8200) > .env 의 API_PORT > 기본 8100
API_PORT ?= $(or $(shell sed -n 's/^API_PORT=//p' .env 2>/dev/null),8100)

.DEFAULT_GOAL := help
.PHONY: help setup install install-backend install-frontend
.PHONY: db-create migrate migration downgrade
.PHONY: qdrant-up qdrant-down qdrant-logs
.PHONY: dev stop backend worker frontend index-photos
.PHONY: test test-backend test-frontend lint lint-backend lint-frontend format build

help: ## 사용 가능한 명령어 목록
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# -----------------------------------------------------------------------------
# 초기 설정
# -----------------------------------------------------------------------------
setup: ## 처음 한 번: .env 확인 + 의존성 설치 + DB 생성 + 마이그레이션
	@test -f .env || (cp .env.example .env && echo ".env 를 생성했습니다. 접속 정보를 확인한 뒤 다시 실행하세요." && exit 1)
	@$(MAKE) install
	@$(MAKE) db-create
	@$(MAKE) migrate

install: install-backend install-frontend ## 백엔드·프론트엔드 의존성 설치

install-backend: ## 백엔드 의존성 설치 (uv sync)
	cd $(BACKEND) && uv sync

install-frontend: ## 프론트엔드 의존성 설치 (pnpm install)
	cd $(FRONTEND) && pnpm install

# -----------------------------------------------------------------------------
# DB
# -----------------------------------------------------------------------------
db-create: ## DB_NAME 데이터베이스가 없으면 생성 (utf8mb4)
	cd $(BACKEND) && uv run python -m app.db.create_database

migrate: ## 마이그레이션 적용 (alembic upgrade head)
	cd $(BACKEND) && uv run alembic upgrade head

migration: ## 마이그레이션 생성 — 예: make migration m="add column"
	@test -n "$(m)" || (echo '메시지가 필요합니다: make migration m="설명"' && exit 1)
	cd $(BACKEND) && uv run alembic revision --autogenerate -m "$(m)"

downgrade: ## 마이그레이션 한 단계 되돌리기
	cd $(BACKEND) && uv run alembic downgrade -1

# -----------------------------------------------------------------------------
# Qdrant (벡터 DB) — 로컬 전용 컨테이너, 포트는 .env 의 QDRANT_PORT
# -----------------------------------------------------------------------------
qdrant-up: ## Qdrant 컨테이너 실행 후 준비될 때까지 대기 (데이터는 볼륨에 유지)
	docker compose up -d qdrant
	@port=$$(grep -E '^QDRANT_PORT=' .env 2>/dev/null | cut -d= -f2); port=$${port:-6333}; \
	for i in $$(seq 1 30); do curl -sf http://localhost:$$port/readyz >/dev/null && echo "Qdrant ready: http://localhost:$$port (대시보드: /dashboard)" && exit 0; sleep 1; done; \
	echo "Qdrant 가 30초 안에 준비되지 않았습니다. make qdrant-logs 로 확인하세요." && exit 1

qdrant-down: ## Qdrant 컨테이너 중지 (데이터 유지)
	docker compose stop qdrant

qdrant-logs: ## Qdrant 로그 보기
	docker compose logs -f qdrant

# -----------------------------------------------------------------------------
# 실행
# -----------------------------------------------------------------------------
dev: ## API 서버 + 워커 + 프론트엔드 동시 실행 (Ctrl+C 로 모두 종료)
	@$(MAKE) -j3 backend worker frontend

stop: ## make dev 로 띄운 API·워커·프론트 종료 (이전 실행이 남아 포트가 막혔을 때)
	API_PORT=$(API_PORT) sh scripts/stop-dev.sh

index-photos: ## 기존 사진 내용 분석(로컬 CLIP) 일괄 등록 — 워커가 처리 (도입 전에 올린 사진용)
	cd backend && uv run python -m app.workers.backfill_photo_contents

backend: ## API 서버 실행 (http://localhost:8100, 코드 변경 시 자동 재시작)
	cd $(BACKEND) && uv run uvicorn app.main:app --reload --port $(API_PORT)

worker: ## Celery 워커 실행 (전용 큐 dasi_uri, app/ 코드가 바뀌면 자동 재시작)
	cd $(BACKEND) && uv run watchfiles --filter python "celery -A app.workers.celery_app worker -Q dasi_uri -l info" app

frontend: ## 프론트엔드 개발 서버 실행 (http://localhost:5174)
	cd $(FRONTEND) && API_PORT=$(API_PORT) pnpm dev

# -----------------------------------------------------------------------------
# 테스트 · 품질 검사
# -----------------------------------------------------------------------------
test: test-backend test-frontend ## 전체 테스트

test-backend: ## 백엔드 테스트 (pytest)
	cd $(BACKEND) && uv run pytest

test-frontend: ## 프론트엔드 테스트 (vitest)
	cd $(FRONTEND) && pnpm test

lint: lint-backend lint-frontend ## 전체 린트·타입 검사

lint-backend: ## 백엔드 ruff + mypy
	cd $(BACKEND) && uv run ruff check . && uv run ruff format --check . && uv run mypy app

lint-frontend: ## 프론트엔드 eslint + 타입 검사
	cd $(FRONTEND) && pnpm lint && pnpm typecheck

format: ## 코드 자동 포맷 (ruff format, prettier)
	cd $(BACKEND) && uv run ruff check --fix . && uv run ruff format .
	cd $(FRONTEND) && pnpm format

build: ## 프론트엔드 프로덕션 빌드
	cd $(FRONTEND) && pnpm build
