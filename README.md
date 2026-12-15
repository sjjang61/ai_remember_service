# 다시, 우리 (가칭)

떠나간 사랑하는 사람(고인)과 나눈 **대화 기록**과 **사진**을 분석해,
고인의 **말투**로 대화하고 **함께한 추억(언제·어디서)** 을 되짚을 수 있게 돕는 **애도(Grief Care) 지원 서비스**입니다.

최종 목표는 의존이 아니라 **건강한 애도와 작별**입니다.

> 설계·윤리 원칙·데이터 파이프라인·API 명세 등 상세 기준은 [CLAUDE.md](CLAUDE.md)를 참고하세요.
> 코드와 문서가 다르면 CLAUDE.md를 먼저 갱신한 뒤 코드를 맞춥니다.

---

## 주요 기능

| 기능 | 설명 |
|---|---|
| 메모리 공간 | 고인별로 격리된 공간 생성, 공동 관리자(owner / editor / viewer) 초대 |
| 대화 기록 업로드 | 카카오톡(PC·Android·iOS·CSV), 라인, SMS Backup XML, 일반 텍스트 자동 감지 |
| 화자 매핑 | 파일 속 이름 중 "고인"과 "나"를 지정. 다른 참여자의 메시지는 제외 |
| 말투 분석 | 종결 어미, 존댓말 비율, 호칭, 웃음·이모지, 자주 쓰는 말 등 페르소나 프로필 생성 (사용자가 수정 가능) |
| 사진 분석 | EXIF 촬영일시·GPS → 역지오코딩 → 시간·장소 클러스터링으로 "추억 이벤트" 생성 |
| 추억 타임라인 / 지도 | 연도별 타임라인, 지도 핀, 이벤트 상세(사진 + 그날의 대화) |
| 페르소나 대화 | 말투 + 추억 검색(RAG) 기반 대화, SSE 스트리밍 |
| 회상 대화 | 추억 카드에서 "이 날 이야기하기"로 해당 추억을 주제로 대화 시작 |
| 작별 편지 | 편지를 남기고 공간을 "추모 보관"(읽기 전용) 상태로 전환 |
| 데이터 삭제 | 원본·분석 결과·대화 이력 전체 파기 (MySQL · Qdrant · S3 · Redis) |

## 윤리 · 안전 원칙

이 서비스에서는 **안전 장치가 모든 기능보다 우선**합니다.

- **AI 고지**: 대화 화면에 "AI가 재구성한 대화"임을 상시 표시하고, 내보내기에도 워터마크를 넣습니다.
- **위기 감지**: 모든 사용자 메시지는 응답 생성 전에 자살·자해 신호를 검사합니다.
  위험이 감지되면 페르소나 응답을 멈추고 상담 연락처(자살예방상담전화 109, 정신건강위기상담 1577-0199, 응급 119)를 안내합니다.
- **출력 필터**: 죽음을 미화하거나 권유하는 표현은 스트리밍 도중에도 차단되어 화면에 표시되지 않습니다.
- **건강한 이용**: 하루 이용시간 소프트 리밋(기본 30분), 장시간 이용 시 휴식 권유, 상담 기관 연계 안내.
- **프라이버시**: 전화번호·계좌·주민번호 등 개인정보 마스킹, 대화 원문 암호화 저장, 얼굴 인식은 사용자가 켤 때만 동작.

---

## 기술 스택

| 영역 | 기술 |
|---|---|
| Frontend | React 18, Vite, TypeScript, TanStack Query, Zustand, Tailwind CSS |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2.0 (async), Alembic, Pydantic v2 |
| Worker | Celery + Redis |
| 저장소 | MySQL 8 (주 저장소), Qdrant (벡터 검색), MinIO / S3 (원본 파일) |
| LLM | OpenAI · Gemini · Claude — 공통 인터페이스, 작업별 라우팅 |

```
.
├── CLAUDE.md            # 서비스 기준 문서
├── Makefile             # 개발용 명령 (make help)
├── docker-compose.yml   # (선택) 인프라를 직접 띄울 때
├── .env.example         # 환경변수 예시
├── backend/             # FastAPI API 서버 + Celery 워커
└── frontend/            # React 웹 앱
```

---

## 로컬 실행

### 빠른 시작 (make)

루트의 [Makefile](Makefile)로 주요 명령을 실행할 수 있습니다. 전체 목록은 `make help`로 확인합니다.

MySQL · Redis · MinIO는 이미 실행 중인 공용 서버에 `.env`의 접속 정보로 연결합니다. Qdrant만 이 프로젝트 전용 컨테이너로 띄웁니다.

```bash
make qdrant-up  # Qdrant 컨테이너 실행 (재부팅 후 Docker 가 켜지면 자동 재시작)
make setup      # 처음 한 번: .env 확인 → 의존성 설치 → DB 생성(없을 때) → DB 마이그레이션
make dev        # API 서버 + Celery 워커 + 프론트엔드를 한 번에 실행 (Ctrl+C로 모두 종료)
make stop       # 이전 실행이 남아 'Address already in use' 가 나면 이 프로젝트 프로세스만 정리
make index-photos  # 사진 내용 분석 도입 전에 올린 사진을 일괄 분석 (로컬 CLIP, 최초 실행 시 모델 약 1GB 다운로드)
```

로그를 따로 보고 싶다면 터미널을 나눠 각각 실행합니다.

```bash
make backend    # API 서버      http://localhost:8100
make worker     # Celery 워커 (backend/app 코드가 바뀌면 자동 재시작)
make frontend   # 프론트엔드    http://localhost:5174
```

| 명령 | 설명 |
|---|---|
| `make install` | 백엔드(uv)·프론트엔드(pnpm) 의존성 설치 |
| `make db-create` | `DB_NAME` 데이터베이스가 없으면 생성 (utf8mb4) |
| `make migrate` | DB 마이그레이션 적용 |
| `make migration m="설명"` | 마이그레이션 파일 생성 |
| `make downgrade` | 마이그레이션 한 단계 되돌리기 |
| `make test` | 백엔드·프론트엔드 테스트 |
| `make lint` | ruff·mypy·eslint·타입 검사 |
| `make format` | 코드 자동 포맷 |
| `make build` | 프론트엔드 프로덕션 빌드 |

API 서버는 다른 프로젝트와 겹치지 않도록 고정 포트 8100(`.env`의 `API_PORT`)을 씁니다. `.env`를 고치거나 `make dev API_PORT=8200`처럼 바꾸면 프론트엔드 프록시도 같은 포트를 따라갑니다.

아래는 make 없이 직접 실행하는 방법입니다.

### 1. 사전 준비

- Python 3.12, [uv](https://docs.astral.sh/uv/)
- Node.js 20 이상, pnpm
- 실행 중인 MySQL 8, Redis 7, MinIO(S3 호환 저장소)
- Docker (Qdrant 컨테이너용)

### 2. 환경변수 설정

```bash
cp .env.example .env
```

`.env` 파일 안에 항목별 설명이 있습니다. 로컬 개발에서 주로 확인할 값은 다음과 같습니다.

| 변수 | 설명 |
|---|---|
| `API_PORT` | API 서버 포트 (기본 8100). `make dev`·`make stop`·프론트엔드 프록시가 이 값을 따릅니다 |
| `DB_HOST` · `DB_PORT` · `DB_NAME` · `DB_USER` · `DB_PASSWORD` | MySQL 접속 정보 |
| `REDIS_HOST` · `REDIS_PORT` · `REDIS_PASSWORD` · `REDIS_DB` | Celery 큐·캐시로 쓰는 Redis 접속 정보 |
| `QDRANT_HOST` · `QDRANT_PORT` | Qdrant 접속 정보. 로컬은 `make qdrant-up`으로 컨테이너 실행 |
| `MINIO_HOST` · `MINIO_PORT` · `MINIO_ACCESS_KEY` · `MINIO_SECRET_KEY` · `MINIO_BUCKET` · `MINIO_SECURE` | MinIO 접속 정보. 버킷은 서버 시작 시 없으면 자동 생성 |
| `MINIO_PUBLIC_URL` | 브라우저용 presigned URL 의 공개 주소 (리버스프록시 사용 시). 프록시는 경로 접두사를 제거하고 Host 헤더를 `MINIO_HOST:MINIO_PORT`로 넘겨야 합니다 |
| `OPENAI_API_KEY` 등 LLM 키 | 하나도 없으면 로컬(`APP_ENV=local`)에서는 고정 응답을 주는 Fake 제공자로 동작합니다 |

### 3. 인프라 연결 (MySQL · Redis · Qdrant · MinIO)

로컬에서는 이미 실행 중인 공용 서버를 사용합니다. `.env`의 접속 정보만 맞추면 됩니다.

- **MySQL**: 데이터베이스가 없으면 `make db-create`(또는 `cd backend && uv run python -m app.db.create_database`)로 만듭니다.
  로컬(`APP_ENV=local`)에서는 MySQL 8 기본 인증을 TLS 없이 쓸 수 있도록 공개키 조회를 허용합니다. 운영에서는 TLS로 접속하세요.
- **Redis**: 다른 프로젝트와 함께 써도 섞이지 않도록 Celery는 전용 큐 `dasi_uri`를, 캐시 키는 `dasi_uri:` 접두사를 씁니다.
- **Qdrant**: `make qdrant-up`(또는 `docker compose up -d qdrant`)으로 컨테이너를 띄웁니다. 포트는 `.env`의 `QDRANT_PORT`를 따르고, 데이터는 Docker 볼륨에 남습니다. 중지는 `make qdrant-down`.
- **Qdrant · MinIO**: 컬렉션과 버킷은 API 서버가 시작될 때 없으면 자동으로 만듭니다.

공용 서버가 없다면 [docker-compose.yml](docker-compose.yml)로 직접 띄울 수 있습니다(선택). compose는 `.env`의 `DB_PORT`·`DB_PASSWORD`·`REDIS_PORT` 등을 그대로 사용합니다.

### 4. Backend (API 서버 + 워커)

```bash
cd backend
uv sync                                   # 의존성 설치
uv run python -m app.db.create_database   # DB 생성 (없을 때만)
uv run alembic upgrade head               # DB 마이그레이션
```

터미널을 두 개 열어 API 서버와 워커를 각각 실행합니다.

```bash
# 터미널 1 — API 서버 (http://localhost:8100)
cd backend
uv run uvicorn app.main:app --reload --port 8100
```

```bash
# 터미널 2 — Celery 워커 (파일 분석, 임베딩, 데이터 파기 등 비동기 작업)
cd backend
uv run celery -A app.workers.celery_app worker -Q dasi_uri -l info
```

- API 문서: http://localhost:8100/docs
- 헬스 체크: http://localhost:8100/healthz
- 서버가 시작될 때 Qdrant 컬렉션과 MinIO 버킷이 없으면 자동으로 만듭니다.

> 워커를 띄우지 않으면 업로드 분석·공간 삭제 같은 비동기 작업이 진행되지 않습니다. 직접 `celery` 로 띄운 워커는 코드가 바뀌어도 자동으로 재시작되지 않으니, 새 작업이 추가되면 다시 시작하세요 (`make worker` 는 자동 재시작).

### 5. Frontend

```bash
cd frontend
pnpm install
pnpm dev                        # http://localhost:5174
```

개발 서버는 `/api` 요청을 `http://localhost:8100`으로 프록시합니다.

---

## 테스트 · 품질 검사

테스트는 MySQL · Qdrant · S3 · LLM 없이 인메모리 대체물로 실행됩니다. 테스트 데이터는 모두 합성(가상) 데이터입니다.

```bash
make test       # 전체 테스트
make lint       # 전체 린트·타입 검사
```

직접 실행할 때는 다음과 같습니다.

```bash
# Backend
cd backend
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy app
```

```bash
# Frontend
cd frontend
pnpm test
pnpm lint && pnpm typecheck
pnpm build
```

## 자주 쓰는 명령어

| 작업 | 명령어 |
|---|---|
| 백엔드 의존성 추가 | `cd backend && uv add <package>` (pip 직접 사용 금지) |
| 마이그레이션 생성 | `make migration m="message"` |
| 마이그레이션 되돌리기 | `make downgrade` |
| API 타입 재생성 | `cd frontend && pnpm gen:api` (API 서버 실행 중이어야 함) |

---

## 위기 상담 연락처

이 서비스를 개발·테스트하는 중에도 도움이 필요하다면 언제든 연락하세요.

- 자살예방상담전화 **109**
- 정신건강위기상담 **1577-0199**
- 응급 **119**
