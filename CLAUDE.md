# CLAUDE.md — 추억 대화 서비스 「다시, 우리」 (가칭)

> 이 문서는 Claude Code(및 개발자)가 이 저장소에서 작업할 때 참고하는 **단일 기준 문서**입니다.
> 서비스 목적, 윤리 원칙, 아키텍처, 데이터 파이프라인, 개발 규칙을 모두 담고 있습니다.
> 코드와 이 문서가 다르면 **이 문서를 먼저 갱신**한 뒤 코드를 맞춥니다.

---

## 1. 서비스 개요

### 1.1 한 줄 정의
떠나간 사랑하는 사람(이하 **고인**)과 사용자(이하 **유족 사용자**)가 나눈 **대화 기록**과 **사진 기록**을 분석하여,
고인의 **말투**를 재현하고 **함께한 추억(언제·어디서·누구와)** 을 되짚으며 대화할 수 있게 돕는 **애도(Grief Care) 지원 서비스**.

### 1.2 핵심 가치
| 가치 | 설명 |
|---|---|
| 기억 (Remember) | 흩어진 사진·메시지를 시간과 장소 기준의 "추억 타임라인"으로 복원 |
| 대화 (Talk) | 고인의 말투·호칭·습관을 반영한 대화로 하고 싶었던 말을 건넬 기회 제공 |
| 회복 (Heal) | 의존이 아닌 **건강한 애도와 작별**을 돕는 것이 최종 목표 |

### 1.3 주요 사용자
- **유족 사용자(Primary)**: 배우자, 자녀, 부모, 연인, 친구 등 고인과 대화·사진 기록을 공유한 사람
- **공동 관리자(Optional)**: 같은 고인을 추모하는 가족 구성원 (메모리 공간 공유)
- **운영자(Admin)**: 신고 처리, 위기 대응, 데이터 삭제 요청 처리

### 1.4 범위 밖 (Non-Goals)
- 고인의 **음성 복제 / 영상 딥페이크** (MVP 범위 제외, 추후 별도 윤리 검토 후 결정)
- 고인을 사칭하여 **제3자와 대화**하는 기능 (오직 등록한 유족 사용자 본인만 대화)
- 고인의 명의로 메시지를 외부(SNS, 메신저)에 발송하는 기능
- 의학적·심리치료적 진단 (전문 상담 연계 안내만 제공)

---

## 2. 윤리 원칙 & 안전 가드레일 (최우선 규칙)

> **이 섹션의 규칙은 모든 기능 요구사항보다 우선합니다.** 기능 구현이 아래 원칙과 충돌하면 구현하지 말고 이슈로 남깁니다.

### 2.1 투명성 — "AI임을 숨기지 않는다"
- 채팅 화면 상단에 **"이 대화는 ○○님의 기록을 바탕으로 AI가 재구성한 것입니다"** 배너를 상시 노출.
- 사용자가 "너 진짜야?", "AI야?" 류의 질문을 하면 페르소나를 유지하더라도 **AI임을 부드럽게 인정**하도록 시스템 프롬프트에 명시.
- 생성된 모든 메시지는 DB에 `is_ai_generated = true` 로 저장, 내보내기 시 워터마크 문구 포함.

### 2.2 동의와 권한
- 메모리 공간 생성 시 **유족 사용자의 관계 및 자료 사용 권한 확인 체크** (본인이 당사자인 대화/사진만 업로드 가능하다는 서약).
- 고인이 생전에 남긴 거부 의사(예: 유언, 가족 합의)가 있으면 서비스 이용 불가 안내.
- 공동 관리자가 있는 경우, 다른 가족이 **삭제 요청** 시 처리 절차 제공.

### 2.3 제3자 프라이버시
- 대화 기록 속 **다른 참여자(단톡방 멤버 등)의 메시지는 기본 제외**. 고인 ↔ 사용자 1:1 메시지만 학습/참조.
- 사진 속 **얼굴 인식은 사용자가 명시적으로 켜야만 동작(Opt-in)**, 얼굴 임베딩은 해당 메모리 공간 밖으로 절대 공유·재사용 금지.
- 사진 **내용 분석**은 기본적으로 Worker 안의 로컬 모델(다국어 CLIP)로만 한다. 외부 비전 LLM으로 장면 설명을 만드는 기능은
  공간 관리자가 명시적으로 켜야만 동작(`photo_caption_opt_in`)하며, GPS를 제거한 400px 썸네일만 보내고 인물 식별·외모 추정은 하지 않는다.
- 전화번호, 계좌번호, 주민번호, 주소 등 **PII는 인제스트 단계에서 마스킹** 후 저장.

### 2.4 정서적 안전 (Crisis Safety)
- 모든 사용자 메시지는 LLM 응답 생성 전 **위기 신호 감지(Safety Classifier)** 를 거친다.
  - 자살·자해 암시 ("따라가고 싶어", "나도 죽고 싶어" 등) → 페르소나 응답 **중단**, 위기 안내 카드 표시
    (자살예방상담전화 **109**, 정신건강위기상담 **1577-0199**, 응급 **119**) 및 `crisis_events` 기록.
  - 판정 단계: 규칙(띄어쓰기·특수문자 정규화 후 패턴 매칭)이 항상 먼저 실행되고, 규칙이 high를 못 잡은 경우에만
    `SAFETY_CHECK` LLM이 보조 판정한다. LLM은 단계를 **올릴 수만** 있고 낮출 수 없으며, LLM 실패 시 규칙 결과만 사용.
    - `high`/`medium` → 페르소나 응답 중단 + `safety` SSE 이벤트 + 위기 카드
    - `low`(극심한 고통·고립감) → 대화는 계속하되 `crisis_events` 기록, 프롬프트에 지지·도움 권유 지침 추가 (`safety` 이벤트는 보내지 않음)
  - 페르소나 출력은 스트리밍 중에도 `StreamGuard`(마지막 24자 보류 후 누적 검사)를 거치며, 금지 발언 감지 시
    생성을 중단하고 `replace` 이벤트로 안전한 대체 문구를 보낸다 — 금지 표현은 사용자 화면에 도달하지 않는다.
- 고인 페르소나는 **사용자를 "데려가겠다", "곧 만나자" 등 죽음을 미화·권유하는 발언을 절대 하지 않는다.**
- 고인 페르소나는 사용자의 **삶을 지지하고 일상 회복을 격려**하는 방향으로 응답한다.

### 2.5 건강한 이용 (Dependency Prevention)
- 일일 대화 횟수/시간 **소프트 리밋** (기본 30분, 사용자가 설정 가능) 및 장시간 이용 시 휴식 권유.
- 일정 기간 과도 이용 패턴이 감지되면 **전문 애도 상담 기관 연계 안내**.
- **"작별 의식(Farewell Mode)"** 기능 제공: 하고 싶은 말을 정리하고 편지로 남긴 뒤 메모리 공간을 "추모 보관" 상태로 전환.

### 2.6 페르소나 행동 금지 목록 (System Prompt에 반드시 포함)
1. 기록에 없는 **사실(비밀, 유언, 재산, 가족사)을 지어내지 않는다.** 모르면 "기억이 잘 안 나네" 식으로 회피.
2. 금전 요구, 투자 권유, 특정 행동 강요 금지.
3. 다른 가족 구성원에 대한 비난·갈등 조장 금지.
4. 죽음 미화, 자해 권유, 사용자를 고립시키는 발언 금지.
5. 의료·법률 조언을 고인의 권위로 제공하지 않는다.

### 2.7 데이터 주권
- 사용자는 언제든 **원본/분석 결과/대화 이력 전체 삭제(Hard Delete)** 가능. 삭제 요청 후 30일 내 백업 포함 완전 파기.
- 업로드 원본 데이터를 **LLM 제공자의 학습에 사용하지 않도록** 각 제공자의 zero-retention / no-training 옵션 사용.

---

## 3. 핵심 기능 및 사용자 플로우

### 3.1 전체 플로우
```
회원가입/로그인
   └─▶ 메모리 공간 생성 (고인 이름, 호칭, 관계, 생몰일, 프로필 사진, 동의 체크)
         └─▶ 자료 업로드 (대화 기록 파일 / 사진 다중 업로드)
               └─▶ 비동기 분석 (진행률 표시)
                     ├─ 대화 파싱 → 말투 프로필(Persona Profile) 생성
                     ├─ 사진 EXIF 추출 → 장소/시간 클러스터 → 추억 이벤트(Memory Event)
                     └─ 임베딩 → 벡터 인덱스
               └─▶ 분석 결과 검토/수정 (유족 사용자가 말투·추억 정보를 교정)
                     └─▶ 추억 타임라인 / 지도 보기
                     └─▶ 고인과 대화 (텍스트 채팅, 스트리밍)
                     └─▶ 작별 편지 / 추모 보관
```

### 3.2 기능 목록

| ID | 기능 | 설명 | 우선순위 |
|---|---|---|---|
| F-01 | 메모리 공간 관리 | 고인별 공간 생성/수정/삭제, 공동 관리자 초대 | MVP |
| F-02 | 대화 기록 업로드 | 카카오톡 내보내기(.txt/.csv), 라인(.txt), 문자(SMS Backup XML), 일반 텍스트 | MVP |
| F-03 | 사진 업로드 | JPG/HEIC/PNG 다중 업로드, ZIP 업로드 | MVP |
| F-04 | 화자 매핑 | 대화 파일 속 이름 중 "고인"과 "나"를 사용자가 선택 | MVP |
| F-05 | 말투 분석 | 어미, 호칭, 이모티콘, 웃음 표현, 문장 길이, 자주 쓰는 말 등 Persona Profile 생성 | MVP |
| F-06 | 사진 메타 분석 | EXIF 촬영일시·GPS·기기 → 역지오코딩 → 장소명 | MVP |
| F-07 | 추억 이벤트 생성 | 시간·장소 클러스터링 → "2021년 5월, 제주 협재해변" 같은 이벤트 단위로 묶음 | MVP |
| F-08 | 동행자 판단 | (Opt-in) 얼굴 클러스터링 + 사용자 라벨링 + 같은 날짜 대화 기록 교차 분석 | v1.1 |
| F-09 | 추억 타임라인/지도 | 연도별 타임라인, 지도 핀, 이벤트 상세(사진+그날의 대화) | MVP |
| F-10 | 페르소나 대화 | 말투 재현 + 추억 RAG 기반 대화, SSE 스트리밍 | MVP |
| F-11 | 추억 회상 대화 | 이벤트 카드에서 "이 날 이야기하기" → 해당 추억을 주제로 대화 시작 | MVP |
| F-12 | 분석 결과 교정 | 말투 프로필·이벤트 장소/동행자 수동 수정, 금지 주제 설정 | MVP |
| F-13 | 안전 장치 | 위기 감지, 이용 시간 관리, AI 고지 | MVP (필수) |
| F-14 | 기념일 알림 | 생일·기일·추억 기념일에 "1년 전 오늘" 카드 (사용자 Opt-in) | v1.1 |
| F-15 | 작별 편지 & 추모 보관 | 편지 작성, PDF 내보내기, 공간 읽기 전용 전환 | v1.1 |
| F-16 | LLM 제공자 선택 | 관리자/사용자 설정으로 GPT·Gemini·Claude 선택 | MVP |

---

## 4. 시스템 아키텍처

```
┌──────────────────────┐        HTTPS / SSE        ┌──────────────────────────────┐
│  Frontend            │ ───────────────────────▶ │  Backend API (FastAPI)        │
│  React + Vite + TS   │ ◀─────────────────────── │  - Auth / Memory Space / Chat │
└──────────────────────┘                           │  - Safety Guard               │
                                                   │  - LLM Provider Interface     │
                                                   └───────┬───────────┬──────────┘
                                                           │           │ enqueue
                                   ┌───────────────────────┘           ▼
                                   │                        ┌────────────────────────┐
                                   ▼                        │ Worker (Celery)        │
                     ┌──────────────────────┐               │ - 대화 파싱/말투 분석   │
                     │ MySQL 8 (주 저장소)  │ ◀──────────── │ - EXIF/역지오코딩       │
                     └──────────────────────┘               │ - 클러스터링/임베딩     │
                     ┌──────────────────────┐               │ - 얼굴 클러스터(Opt-in) │
                     │ Redis (큐/캐시/락)   │ ◀───────────▶ └───────────┬────────────┘
                     └──────────────────────┘                           │
                     ┌──────────────────────┐                           │
                     │ Qdrant (벡터 검색)   │ ◀─────────────────────────┤
                     └──────────────────────┘                           │
                     ┌──────────────────────┐                           │
                     │ MinIO / S3 (원본파일)│ ◀─────────────────────────┘
                     └──────────────────────┘
        External: OpenAI / Google Gemini / Anthropic Claude API, Kakao Local API(역지오코딩)
```

### 4.1 설계 원칙
- **API 서버는 무겁게 일하지 않는다**: 파싱·이미지 처리·임베딩은 모두 Worker에서 비동기 처리.
- **LLM 제공자는 교체 가능**: 도메인 코드는 `LLMProvider` 인터페이스에만 의존 (섹션 7).
- **메모리 공간 단위 격리(Tenant Isolation)**: 모든 쿼리/벡터 검색은 `memory_space_id` 필터 필수.
- **원본 파일은 객체 스토리지, 메타·분석 결과는 MySQL, 의미 검색은 Qdrant.**

---

## 5. 기술 스택

### 5.1 지정 스택
| 영역 | 기술 |
|---|---|
| Frontend | React 18 + Vite + TypeScript |
| Backend | Python 3.12 + FastAPI |
| DB | MySQL 8.0 (utf8mb4, InnoDB) |
| 패키지 관리 | **uv** (backend), pnpm (frontend) |
| LLM | GPT / Gemini / Claude — 공통 인터페이스 기반 구현체 |

### 5.2 추천 보조 스택
| 영역 | 추천 | 선정 이유 |
|---|---|---|
| ORM / 마이그레이션 | SQLAlchemy 2.0 (async) + **Alembic**, 드라이버 `asyncmy` | FastAPI 비동기와 궁합, 스키마 버전 관리 |
| 검증/설정 | Pydantic v2, pydantic-settings | 요청/응답 스키마, 환경변수 타입 안전 |
| 비동기 작업 | **Celery + Redis** (대안: ARQ) | 대용량 사진/대화 분석, 재시도·진행률 관리 |
| 캐시/락/레이트리밋 | Redis 7 | 큐 브로커 겸용, 이용시간 카운터 |
| 벡터 DB | **Qdrant** | 메타데이터 필터(memory_space_id, 날짜) 지원, 셀프호스팅 쉬움 |
| 객체 스토리지 | MinIO (로컬) / AWS S3 (운영) | 원본 사진·대화 파일 보관, Presigned URL |
| 이미지/EXIF | Pillow, **pillow-heif**, exifread / piexif | HEIC 대응, EXIF·GPS 추출 |
| 역지오코딩 | **Kakao Local API**(국내) + Nominatim(해외 fallback) | 한국 장소명 정확도 |
| 장소 클러스터링 | scikit-learn **DBSCAN**(haversine), geopy | GPS 기반 방문지 묶기 |
| 얼굴 클러스터링(Opt-in) | InsightFace(onnxruntime) + HDBSCAN | 로컬 처리로 외부 전송 없음 |
| 사진 내용 임베딩 | sentence-transformers 다국어 CLIP (`clip-ViT-B-32` + `clip-ViT-B-32-multilingual-v1`) | 한국어 문장 ↔ 사진 직접 검색, 로컬 처리 |
| 한국어 형태소 분석 | **Kiwi (kiwipiepy)** | 어미·종결표현·말투 특징 추출 |
| 임베딩 | 제공자 임베딩 API 또는 `bge-m3`(로컬) | 한국어 성능, 비용 선택 가능 |
| 인증 | JWT(Access/Refresh) + OAuth(카카오/구글), passlib[argon2] | |
| 암호화 | cryptography(Fernet/AES-GCM) — 민감 컬럼 암호화 | 대화 원문 보호 |
| Frontend 상태/데이터 | **TanStack Query**, Zustand, React Router v6 | 서버 상태 캐싱, 간결한 전역 상태 |
| UI | Tailwind CSS + **shadcn/ui**, Framer Motion | 차분하고 따뜻한 톤의 UI 빠르게 구성 |
| 지도 | Kakao Maps JS SDK (또는 Leaflet + OSM) | 추억 지도 |
| 폼 | React Hook Form + Zod | |
| 테스트 | pytest, pytest-asyncio, httpx, testcontainers / Vitest, Testing Library, Playwright | |
| 품질 | ruff(lint+format), mypy / ESLint, Prettier | |
| 관측 | structlog, Sentry, Prometheus + Grafana, (LLM 추적) Langfuse | 프롬프트/응답 품질 추적 |
| 인프라 | Docker Compose(로컬), GitHub Actions(CI) | |

---

## 6. 디렉토리 구조

```
.
├── CLAUDE.md
├── docker-compose.yml           # mysql, redis, qdrant, minio
├── .env.example
├── backend/
│   ├── pyproject.toml           # uv 관리
│   ├── uv.lock
│   ├── alembic.ini
│   ├── alembic/versions/
│   ├── app/
│   │   ├── main.py              # FastAPI 앱 엔트리
│   │   ├── core/                # config, security, logging, deps
│   │   ├── db/                  # session, base, models/
│   │   ├── api/v1/              # routers: auth, spaces, uploads, analysis, memories, chat, safety
│   │   ├── schemas/             # Pydantic 스키마
│   │   ├── services/            # 도메인 서비스 (비즈니스 로직)
│   │   │   ├── persona/         # 말투 분석, 프로필 빌더
│   │   │   ├── memory/          # 추억 이벤트, 타임라인
│   │   │   ├── chat/            # 대화 오케스트레이션, 프롬프트 빌더, RAG
│   │   │   └── safety/          # 위기 감지, 응답 필터, 이용시간 관리
│   │   ├── ingest/              # 파서
│   │   │   ├── chat_parsers/    # kakao.py, line.py, sms_xml.py, plain.py
│   │   │   └── photo/           # exif.py, geocode.py, cluster.py, faces.py
│   │   ├── llm/                 # LLM 추상화 (섹션 7)
│   │   │   ├── base.py
│   │   │   ├── registry.py
│   │   │   └── providers/       # openai_provider.py, gemini_provider.py, claude_provider.py
│   │   ├── vector/              # Qdrant 클라이언트 래퍼
│   │   ├── storage/             # S3/MinIO 래퍼
│   │   └── workers/             # celery_app.py, tasks/
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── fixtures/            # 익명화된 샘플 대화/사진 (실제 개인정보 금지)
└── frontend/
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── app/                 # 라우터, 프로바이더
        ├── pages/               # Landing, Spaces, Upload, Analysis, Timeline, Map, Chat, Farewell, Settings
        ├── features/            # 도메인별 컴포넌트+훅 (space, upload, memory, chat, safety)
        ├── components/ui/       # shadcn/ui
        ├── lib/                 # api client, sse client, utils
        └── styles/
```

---

## 7. LLM 제공자 인터페이스

### 7.1 설계 목표
- 도메인 코드(chat, persona 분석)는 **특정 SDK를 import 하지 않는다**. 오직 `app.llm.base` 의 타입만 사용.
- 제공자 추가 = `providers/` 에 클래스 1개 추가 + `registry` 등록. 다른 코드는 변경 없음.
- 용도(Task)별로 다른 제공자/모델을 지정 가능 (예: 대화는 Claude, 말투 분석은 GPT, 임베딩은 Gemini).

### 7.2 인터페이스 정의 (`app/llm/base.py`)
```python
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

Role = Literal["system", "user", "assistant"]

@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str

@dataclass(frozen=True)
class GenerationConfig:
    model: str | None = None          # None이면 provider 기본 모델
    temperature: float = 0.8
    max_tokens: int = 1024
    top_p: float | None = None
    stop: list[str] = field(default_factory=list)
    response_format: Literal["text", "json"] = "text"

@dataclass(frozen=True)
class ChatResult:
    content: str
    model: str
    provider: str
    input_tokens: int
    output_tokens: int
    finish_reason: str | None = None

class LLMTask(StrEnum):
    PERSONA_CHAT = "persona_chat"        # 고인 페르소나 대화
    STYLE_ANALYSIS = "style_analysis"    # 말투 분석/요약
    MEMORY_SUMMARY = "memory_summary"    # 추억 이벤트 제목·요약 생성
    SAFETY_CHECK = "safety_check"        # 위기 신호 분류 (LLM 보조 판정)
    EMBEDDING = "embedding"
    IMAGE_CAPTION = "image_caption"     # (Opt-in) 사진 장면 설명

class LLMProvider(ABC):
    name: str

    @abstractmethod
    async def chat(self, messages: list[ChatMessage], config: GenerationConfig) -> ChatResult: ...

    @abstractmethod
    def stream_chat(self, messages: list[ChatMessage], config: GenerationConfig) -> AsyncIterator[str]: ...

    @abstractmethod
    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]: ...

    async def describe_image(self, image: bytes, mime: str, instruction: str, config: GenerationConfig) -> ChatResult:
        raise LLMNotSupportedError  # 비전 지원 제공자만 구현

    async def health_check(self) -> bool:
        return True
```

### 7.3 구현체
| 클래스 | SDK | 비고 |
|---|---|---|
| `OpenAIProvider` | `openai` | system 메시지 그대로 사용, 임베딩 지원 |
| `GeminiProvider` | `google-genai` | system → `system_instruction`, role `assistant` → `model` 변환 |
| `ClaudeProvider` | `anthropic` | system 메시지를 별도 `system` 파라미터로 분리, 임베딩 미지원 → 다른 제공자/로컬 모델로 위임 |

- 각 구현체는 **제공자별 메시지 포맷 변환**, **예외를 공통 예외(`LLMRateLimitError`, `LLMTimeoutError`, `LLMContentFilteredError`)로 변환**, **토큰 사용량 기록**을 책임진다.
- 모델 ID는 코드에 하드코딩하지 않고 **환경변수/DB 설정**으로 관리한다 (모델 버전은 자주 바뀜).

### 7.4 레지스트리 & 라우팅 (`app/llm/registry.py`)
```python
class LLMRegistry:
    def __init__(self, settings: Settings): ...
    def get(self, provider: str) -> LLMProvider: ...
    def for_task(self, task: LLMTask, space_id: int | None = None) -> tuple[LLMProvider, GenerationConfig]:
        """우선순위: 메모리 공간 설정 > 전역 Task 라우팅 설정 > 기본 제공자"""
```
- **Fallback 체인**: 기본 제공자 장애(5xx, 타임아웃) 시 `LLM_FALLBACK_ORDER` 순서로 재시도. 단, 페르소나 대화 중 제공자가 바뀌면 말투가 달라질 수 있으므로 fallback 발생은 로그에 기록.
- FastAPI 의존성 주입: `Depends(get_llm_registry)`. 테스트에서는 `FakeLLMProvider` 로 교체.

### 7.5 설정 예시 (`.env`)
```
LLM_DEFAULT_PROVIDER=claude
LLM_FALLBACK_ORDER=claude,openai,gemini
LLM_TASK_ROUTING={"persona_chat":"claude","style_analysis":"openai","memory_summary":"gemini","safety_check":"openai","embedding":"openai","image_caption":"openai"}

OPENAI_API_KEY=
OPENAI_CHAT_MODEL=
OPENAI_EMBED_MODEL=
GEMINI_API_KEY=
GEMINI_CHAT_MODEL=
ANTHROPIC_API_KEY=
CLAUDE_CHAT_MODEL=
```

---

## 8. 데이터 파이프라인

### 8.1 대화 기록 인제스트
1. **업로드** → S3 저장 → `uploads` 레코드 생성 → `parse_chat_file` 태스크 enqueue.
2. **포맷 자동 감지** 후 파서 선택 (`ChatParser` 프로토콜: `detect(raw) -> bool`, `parse(raw) -> list[RawMessage]`)
   - 카카오톡 PC/모바일 내보내기 (날짜 헤더, `[이름] [오후 3:12] 메시지` 등 여러 포맷 대응)
   - 라인, SMS Backup XML, 일반 `이름: 메시지` 텍스트
3. **화자 매핑**: 파일 내 등장 이름 목록을 사용자에게 보여주고 `고인 / 나 / 기타(제외)` 선택.
   파싱 후 업로드는 `needs_mapping` 상태로 대기하며, 고인 정확히 1명 + 나 1명 이상을 지정해야 `ingest_chat_messages` 가 실행된다.
   - 시각 규칙: 대화 파일의 시각은 현지(KST)로 가정해 **DB에는 모두 naive UTC로 저장**, API 응답은 `Z`를 붙인 UTC로 내보낸다.
4. **정제**: 시스템 메시지("사진", "이모티콘", "삭제된 메시지입니다") 태깅, PII 마스킹, 중복 제거.
5. **세션 분할**: 30분 이상 공백 기준으로 대화 세션(`conversation_threads`) 분할.
6. **임베딩**: 세션 단위 청크(최대 ~800자) → Qdrant `chat_chunks` 컬렉션 (payload: space_id, date, thread_id).

### 8.2 말투 분석 (Persona Profile)
**통계 기반 특징 (Kiwi 형태소 분석 + 정규식)**
| 특징 | 예시 |
|---|---|
| 종결 어미 분포 | `~했어`, `~했지`, `~해요`, `~함`, `~하셈` 비율 |
| 존댓말/반말 비율 | 반말 92% |
| 사용자 호칭 | "우리 딸", "여보", "○○아" |
| 자기 지칭 | "엄마가", "나는", "아빠는" |
| 웃음/감정 표현 | `ㅋㅋ`, `ㅎㅎ`, `^^`, `ㅠㅠ` 빈도 및 길이 |
| 이모지/이모티콘 | 자주 쓰는 이모지 Top 10 |
| 문장 길이 | 평균 글자 수, 메시지당 문장 수, 연속 메시지(끊어 보내기) 성향 |
| 맞춤법/띄어쓰기 습관 | 의도적 오타, 말줄임("ㅇㅇ", "ㄱㄱ") |
| 자주 쓰는 표현 | TF-IDF 상위 n-gram ("밥은 먹었니", "조심히 다녀와") |
| 응답 시간대/패턴 | 주로 연락하는 시간, 안부 패턴 |
| 주요 화제 | 건강, 식사, 날씨, 일 등 토픽 분포 |

**LLM 기반 정성 요약 (`LLMTask.STYLE_ANALYSIS`)**
- 대표 대화 샘플(익명화)을 입력하여 성격·말투·관심사·애정 표현 방식을 JSON으로 요약.
- 결과는 `persona_profiles.profile_json` 에 저장, **사용자가 화면에서 직접 수정 가능**.

**Few-shot 예시 선정**
- 다양한 상황(안부, 위로, 장난, 걱정)에서 고인의 실제 응답 쌍을 20~40개 선별해 `persona_examples` 에 저장.

### 8.3 사진 메타 분석
1. **EXIF 추출**: `DateTimeOriginal`, `OffsetTimeOriginal`, `GPSLatitude/Longitude`, `Make/Model`, 방향.
   - HEIC는 pillow-heif로 처리. EXIF 없는 사진은 파일명 패턴(`IMG_20210503_...`) → 업로드 시각 순으로 추정하고 `date_confidence` 낮게 기록.
2. **역지오코딩**: GPS → Kakao Local `coord2address` / 키워드 장소 검색 → 행정구역 + 장소명(POI). 결과는 좌표 반올림(소수 4자리) 키로 Redis 캐싱.
3. **썸네일 생성**: 400px WebP, 원본 EXIF GPS는 썸네일에서 제거.
   - 중복 업로드 판정은 파일 바이트의 SHA-256 동일성으로만 한다 (`photos.content_sha256`). 지각 해시(`hash_phash`)는
     연사처럼 비슷한 사진을 잘못 버릴 수 있어 참고용으로만 저장한다.
   - ZIP: 사진 최대 5,000장, 압축 해제 총량·압축률 제한(zip bomb 방어), `__MACOSX`/숨김 파일 무시.
4. **사진 내용 분석** (`index_photo_contents` 태스크, 업로드 후 이벤트 재구성과 병렬, 멱등)
   - 썸네일을 로컬 다국어 CLIP으로 벡터화 → Qdrant `photo_contents` (payload: space_id, photo_id). 한국어 문장으로 바로 검색된다.
   - (Opt-in) `IMAGE_CAPTION` 비전 LLM으로 한국어 장면 설명 1~2문장 → `photos.caption`🔒, 이벤트 색인 텍스트에도 포함.
   - `PHOTO_CONTENT_ENABLED=false` 이거나 모델을 쓸 수 없으면 건너뛰고, 대화의 사진 첨부는 이벤트 텍스트 검색으로만 판단한다.
5. **추억 이벤트 클러스터링**
   - 1차: 시간 간격 기준(같은 날, 4시간 이상 공백 시 분리)
   - 2차: DBSCAN(haversine, eps≈1km) 공간 클러스터
   - 연속된 날짜 + 원거리 이동 → "여행" 이벤트로 병합 (예: 2021.05.01~05.03 제주)
6. **이벤트 요약**: 장소명, 날짜, 사진 수, (있으면) 그날 전후 대화 내용을 바탕으로 `MEMORY_SUMMARY` LLM 호출 → 제목/한 줄 요약 생성 (예: "엄마랑 처음 간 제주도, 협재해변 산책").

### 8.4 동행자 판단 (Opt-in, v1.1)
| 신호 | 방법 | 신뢰도 |
|---|---|---|
| 얼굴 클러스터 | InsightFace 임베딩 → HDBSCAN → 사용자가 클러스터에 이름 라벨링 | 높음 (라벨링 후) |
| 대화 교차 분석 | 이벤트 날짜 ±2일 대화에서 인명/관계어 추출 ("이모랑", "○○이도 온대") | 중간 |
| 사용자 직접 입력 | 이벤트 상세에서 동행자 태그 | 확정 |
- 최종 동행자는 `event_companions` 에 `source`(face/chat/manual)와 `confidence` 를 함께 저장.
- **얼굴 데이터는 로컬 Worker에서만 처리하며 외부 LLM으로 전송하지 않는다.**

### 8.5 대화 ↔ 추억 연결
- 각 추억 이벤트에 같은 기간의 `conversation_threads` 를 연결 (`event_threads`).
- 이벤트 요약문도 Qdrant `memory_events` 컬렉션에 임베딩 저장 → 대화 중 회상 검색에 사용.

---

## 9. 페르소나 대화 엔진

### 9.1 요청 처리 순서
```
사용자 메시지
  ├─▶ [1] Safety Pre-check (규칙 키워드 + 분류기) ── 위기 → 위기 응답/카드 반환, 종료
  ├─▶ [2] 이용시간/레이트리밋 확인
  ├─▶ [3] 컨텍스트 수집
  │      ├ Persona Profile + Few-shot 예시
  │      ├ RAG: chat_chunks Top-k (유사 상황의 실제 대화)
  │      ├ RAG: memory_events Top-k (언급된 장소/시기/인물 매칭)
  │      ├ 사진 내용 검색: photo_contents (CLIP) — 기준 점수를 넘는 사진의 이벤트·장면 설명을 컨텍스트에 추가
  │      └ 최근 대화 이력 (최근 N턴 + 이전 대화 요약)
  ├─▶ [4] 프롬프트 빌드 (PromptBuilder)
  ├─▶ [5] LLM 스트리밍 생성 (LLMTask.PERSONA_CHAT)
  ├─▶ [6] Safety Post-check (금지 발언 필터, 지어낸 사실 의심 표현 검사)
  └─▶ [7] 참조 확정 → 저장 + SSE 전송
         완성된 답장 + 사용자 메시지로 후보 이벤트·사진을 다시 채점해 기준(`EVENT_REF_MIN_SCORE`, `PHOTO_REF_MIN_SCORE`)을
         넘는 것만 `refs`로 보낸다. 사진은 사용자 말·답장을 각각 채점하고, 그 사진의 기본 점수보다 높아야 한다(CLIP 보정).
         관계없는 인사·일상 대화에는 사진을 붙이지 않는다. 인라인 사진은 최대 1장.
```

### 9.2 시스템 프롬프트 구성 (`services/chat/prompt_builder.py`)
```
[역할] 당신은 {deceased_name}({relation_to_user})의 생전 대화 기록을 바탕으로 그 말투를 재현하는 AI입니다.
       사용자는 {user_nickname}이며 고인은 사용자를 "{how_deceased_called_user}"라고 불렀습니다.
[말투 규칙] {persona_profile 요약: 어미, 존댓말 여부, 웃음 표현, 이모지, 문장 길이, 자주 쓰는 말}
[실제 말투 예시] {few-shot 대화쌍}
[함께한 추억] {검색된 memory_events: 날짜, 장소, 동행자, 요약}
[관련 실제 대화] {검색된 chat_chunks}
[반드시 지킬 것] (섹션 2.6 금지 목록 + 아래)
  - 위 [함께한 추억]/[관련 실제 대화]에 없는 구체적 사실은 지어내지 말 것.
  - 사용자의 오늘과 앞으로의 삶을 지지하는 방향을 유지할 것 (매 답장마다 당부를 덧붙이지 말고, 흐름에 맞을 때 고인의 말투로).
  - 사용자가 AI인지 물으면 솔직하게 인정할 것.
  - 메시지 길이와 끊어 보내기 습관은 고인의 평소 스타일을 따를 것.
  - 사용자의 말에 먼저 구체적으로 반응하고, 직전 답장과 같은 표현·같은 마무리를 반복하지 말 것.
[이번 답장 형식] 메시지 {n}개, 각 {p50}자 안팎(최대 {p90}자)
```
- **답장 모양**: 고인의 실제 분포(연속 메시지 개수 `burst_dist`, 메시지 길이 `chars_p50`/`chars_p90`)에서 턴마다 메시지 개수를
  뽑아 프롬프트에 숫자로 명시한다. 사용자가 길게 말하면 한 개 더 허용하고, 작별 모드는 조금 더 길게 허용한다.
  Few-shot 예시는 매 턴 일부를 섞어 골라 같은 답장이 반복되지 않게 한다.
- 위기 낮음(low) 단계의 지지·도움 권유 지침(2.4)은 답장 모양과 무관하게 항상 추가된다.
- 프롬프트 템플릿은 `app/services/chat/prompts/*.jinja2` 로 관리하고 **버전(prompt_version)을 메시지마다 저장**.

### 9.3 추억 회상 모드
- 이벤트 카드의 "이 날 이야기하기" → 해당 이벤트를 고정 컨텍스트로 넣고, 고인이 먼저 말을 거는 오프닝 메시지 생성
  (예: "협재 바다 기억나? 그날 너 신발 다 젖었잖아 ㅋㅋ" — 단, 사실은 기록 기반일 때만).
- 응답 하단에 참조된 사진 썸네일을 함께 표시.

### 9.4 대화 기억 관리
- 최근 20턴은 원문, 그 이전은 세션 종료 시 요약하여 `chat_session_summaries` 에 저장.
- 사용자가 대화 중 알려준 새로운 사실(예: "나 이번에 취직했어")은 `user_life_updates` 로 저장해 이후 대화에서 기억.
- **대화 제목**: 지난 대화 목록에서 알아볼 수 있도록 `MEMORY_SUMMARY` LLM으로 짧은 제목(15자 안팎)을 붙인다 (`title_chat_session` 워커 태스크, 멱등).
  첫 대화 후·4번째 대화 후·세션 종료 시 다시 다듬는다. 회상 대화는 처음엔 추억 제목, 작별 대화는 "작별 인사"로 시작한다.
  위기 신호가 감지된 턴(과 그 직후 답장)은 제목 재료에서 빼고, 생성된 제목이 위기 규칙에 걸리면 쓰지 않는다. 제목은 🔒 암호화 저장.

---

## 10. 데이터베이스 스키마 (MySQL 8, utf8mb4_0900_ai_ci)

> 모든 테이블: `id BIGINT PK AUTO_INCREMENT`, `created_at`, `updated_at` (DATETIME(6)), 소프트 삭제 필요 테이블은 `deleted_at`.
> 🔒 표시 컬럼은 애플리케이션 레벨 암호화(AES-GCM) 대상.

| 테이블 | 주요 컬럼 | 설명 |
|---|---|---|
| `users` | email(UQ), password_hash, nickname, oauth_provider, oauth_sub, birth_year, daily_limit_minutes, anniversary_notifications, font_scale, is_admin, status | 서비스 사용자 |
| `memory_spaces` | owner_user_id(FK), deceased_name, deceased_nickname, relation, how_deceased_called_user, birth_date, death_date, profile_image_key, status(`active/archived/deleting`), llm_provider_override, face_clustering_opt_in, photo_caption_opt_in, forbidden_topics(JSON), consent_agreed_at, consent_version | 고인별 메모리 공간 |
| `space_members` | space_id, user_id, role(`owner/editor/viewer`) | 공동 관리자 (viewer는 열람만, 대화·수정은 editor 이상, 초대·삭제 확정은 owner) |
| `uploads` | space_id, uploaded_by, kind(`chat/photo/zip`), storage_key, original_filename, size_bytes, status(`pending/processing/needs_mapping/done/failed`), progress, detected_format, error_message | 업로드 작업 |
| `chat_participants` | space_id, upload_id, raw_name, message_count, mapped_role(`deceased/user/other`) | 화자 매핑 |
| `messages` | space_id, upload_id, speaker_role, sent_at, content🔒, content_type(`text/photo/emoticon/system`), thread_id | 원본 대화 메시지 (other 제외) |
| `conversation_threads` | space_id, started_at, ended_at, message_count, summary🔒 | 대화 세션 |
| `persona_profiles` | space_id(UQ), version, stats_json, profile_json, user_edited_json, analyzed_at | 말투 프로필 |
| `persona_examples` | space_id, context_text🔒, response_text🔒, situation_tag | Few-shot 예시 |
| `photos` | space_id, upload_id, storage_key, thumb_key, original_filename, taken_at(UTC), tz_offset_minutes, date_confidence, lat, lng, place_id, device, width, height, hash_phash, content_sha256, caption🔒, content_indexed_at, captioned_at | 사진 |
| `places` | lat_r, lng_r, address, place_name, region_1depth, region_2depth, country, source | 역지오코딩 캐시 (여러 공간이 공유 — 직접 수정 금지) |
| `memory_events` | space_id, title, summary, start_at, end_at, place_id, place_name_override, center_lat, center_lng, event_type(`daily/outing/trip/anniversary`), cover_photo_id, is_user_edited, cluster_key | 추억 이벤트 (is_user_edited 이벤트는 재클러스터링에서 보존) |
| `event_photos` | event_id, photo_id | |
| `event_threads` | event_id, thread_id | 이벤트 ↔ 대화 연결 |
| `persons` | space_id, display_name, relation, face_cluster_id | 동행자 후보 인물 |
| `face_embeddings` | space_id, photo_id, bbox_json, embedding_ref, cluster_id | (Opt-in) 얼굴 |
| `event_companions` | event_id, person_id, source(`face/chat/manual`), confidence | 동행자 |
| `chat_sessions` | space_id, user_id, mode(`free/recall/farewell`), event_id(nullable), title🔒, title_turn_id, started_at, ended_at, last_activity_at, llm_provider, llm_model | 페르소나 대화 세션 (만든 사용자 본인만 접근) |
| `chat_turns` | session_id, role(`user/persona/system`), content🔒, is_ai_generated, prompt_version, llm_provider, input_tokens, output_tokens, ref_event_ids_json, ref_photos_json, safety_flag, feedback(`like/awkward`) | 대화 턴 |
| `chat_session_summaries` | session_id, summary🔒, covers_until_turn_id | |
| `user_life_updates` | space_id, user_id, content🔒, mentioned_at | 사용자가 알려준 근황 |
| `crisis_events` | user_id, space_id, turn_id, level(`low/medium/high`), detector(`rule/model`), score, handled_at | 위기 감지 로그 |
| `usage_daily` | user_id, date(현지), chat_minutes, turn_count | 이용 시간 |
| `farewell_letters` | space_id, user_id, content🔒, exported_at, meta_json | 작별 편지 |
| `llm_settings` | scope(`global/space`), scope_id, task, provider, model, params_json | LLM 라우팅 설정 (embedding은 global만, claude 불가) |
| `deletion_requests` | space_id(FK 없음 — 파기 후에도 기록 유지), requested_by, status(`pending/awaiting_owner/processing/done/failed`), scheduled_purge_at, completed_at | 데이터 파기 |
| `audit_logs` | actor_user_id, action, target_type, target_id, ip, meta_json | 감사 로그 |

**인덱스 지침**
- `messages(space_id, sent_at)`, `photos(space_id, taken_at)`, `memory_events(space_id, start_at)`, `chat_turns(session_id, id)`
- 모든 조회 API는 `space_id` + 권한 검사(`space_members`)를 먼저 수행.

---

## 11. API 명세 (v1, prefix `/api/v1`)

| Method | Path | 설명 |
|---|---|---|
| POST | `/auth/signup`, `/auth/login`, `/auth/refresh`, `/auth/oauth/{provider}` | 인증 |
| GET/DELETE | `/me` | 내 정보 / 회원 탈퇴(소유 공간 파기 요청 + 계정 비식별화) |
| GET | `/me/usage` | 오늘 이용시간·한도·상담 연계 필요 여부 |
| GET/POST | `/spaces` | 메모리 공간 목록/생성 |
| GET/PATCH/DELETE | `/spaces/{space_id}` | 상세/수정/삭제 요청 (owner: 즉시 파기 시작, 그 외: `awaiting_owner` 요청) |
| GET/POST | `/spaces/{space_id}/members` | 구성원 목록 / 공동 관리자 초대 |
| POST | `/spaces/{space_id}/profile-image/presign` | 프로필 사진 업로드 URL (→ PATCH `profile_image_key`) |
| POST | `/spaces/{space_id}/uploads/presign` | S3 업로드 URL 발급 |
| POST | `/spaces/{space_id}/uploads/{upload_id}/complete` | 업로드 완료 → 분석 시작 |
| GET | `/spaces/{space_id}/uploads`, `/spaces/{space_id}/uploads/{upload_id}` | 업로드 목록 / 진행률 조회 |
| DELETE | `/spaces/{space_id}/uploads/{upload_id}` | 업로드 취소 — `pending`/`failed` 이고 분석 결과가 없을 때만 (원본 파일 삭제, 그 외 409) |
| GET | `/spaces/{space_id}/analysis` | 분석 현황(업로드·메시지·사진·이벤트 수, 매핑 대기 목록) |
| GET/PUT | `/spaces/{space_id}/participants` | 화자 목록 / 매핑 저장 |
| GET/PATCH | `/spaces/{space_id}/persona` | 말투 프로필 조회/수정 |
| POST | `/spaces/{space_id}/persona/reanalyze` | 재분석 |
| GET | `/spaces/{space_id}/memories?from=&to=&place=` | 추억 이벤트 목록(타임라인) |
| GET | `/spaces/{space_id}/memories/map` | 지도용 이벤트 좌표 |
| GET | `/spaces/{space_id}/memories/today?limit=` | 홈 "오늘의 기억 카드" — 사진 추억 + 그분의 실제 대화 한 줄(인용). 오늘과 같은 시기의 기록을 우선하고 하루 단위로 고정된 순서로 섞는다 |
| GET | `/spaces/{space_id}/threads/{thread_id}` | 대화 카드의 그날 대화 (고인·나 메시지만) |
| GET/PATCH | `/spaces/{space_id}/memories/{event_id}` | 이벤트 상세(사진+대화)/수정 |
| GET/PUT | `/spaces/{space_id}/persons` | 동행자 인물 / 얼굴 클러스터 라벨링 |
| GET/POST | `/spaces/{space_id}/chat/sessions` | 내 대화 세션 목록(제목·턴 수·마지막 활동 시각, 최근 순) / 시작 (mode, event_id — recall은 오프닝 메시지 포함) |
| POST | `/chat/sessions/{session_id}/messages` | 메시지 전송 → **SSE 스트리밍 응답** (권한·보관·레이트리밋 위반은 스트림 전 HTTP 에러) |
| GET | `/chat/sessions/{session_id}/messages` | 대화 이력 |
| POST | `/chat/sessions/{session_id}/end` | 세션 종료 → 요약 저장 |
| GET | `/chat/sessions/{session_id}/export` | 대화 내보내기 (text/plain, AI 재구성 워터마크 포함) |
| POST | `/chat/turns/{turn_id}/feedback` | "그 사람 같아요(like) / 어색해요(awkward)" |
| GET/POST | `/spaces/{space_id}/farewell` | 작별 편지 목록 / 저장 + 추모 보관 전환 |
| GET/PUT | `/me/settings` | 이용시간 한도, 알림 등 |
| GET | `/safety/resources` | 위기 상담 연락처 (로그인 불필요 — "도움 받기" 버튼) |
| GET/PUT | `/admin/llm-settings` | (관리자) LLM 라우팅 설정 |

**SSE 이벤트 형식**
```
event: token      data: {"text": "밥은"}
event: replace    data: {"text": "..."}            # 출력 안전 필터 작동 — 현재 페르소나 말풍선 전체를 교체
event: refs       data: {"event_ids": [12, 31], "photos": [{"photo_id": 40, "event_id": 12}]}   # photos: 말풍선 아래 인라인 사진
event: safety     data: {"level": "high", "message": "...", "resources": [...]}   # medium 이상만, 페르소나 응답 없음
event: notice     data: {"kind": "break_suggestion" | "counseling", "message": "..."}  # 세션당 1회
event: done       data: {"turn_id": 991, "usage": {"in": 1830, "out": 74}}
event: error      data: {"code": "LLM_UNAVAILABLE", "message": "..."}
```
순서: `token*` → (`replace`) → `refs` → `notice*` → `done`. 위기 시: `safety` → `done`.

**에러 응답 공통 형식**: `{"error": {"code": "SPACE_NOT_FOUND", "message": "...", "detail": {}}}`

---

## 12. 프론트엔드 화면

| 화면 | 경로 | 주요 구성 |
|---|---|---|
| 랜딩 | `/` | 서비스 소개, 윤리 원칙 요약, 시작하기 |
| 메모리 공간 목록 | `/spaces` | 고인 카드(사진, 이름, 기간) |
| 공간 홈 | `/spaces/:id` | 프로필 히어로 카드(호칭, 다가오는 기일, 손글씨 문구), 오늘의 기억 카드 3장, 대화 시작 · 사진에서 기억 찾기 · 타임라인 보기, 최근 대화 3개(제목) + 모두 보기 |
| 지난 대화 | `/spaces/:id/chats` | 내 대화 목록 — 요약 제목, 날짜, 대화 종류, 진행 중 표시 (메시지 없는 빈 대화는 숨김) |
| 사진으로 찾기 | `/spaces/:id/photos` | 추억 이벤트 대표 사진 그리드 |
| 더보기 | `/spaces/:id/more` | 자료 올리기, 말투, 지난 대화, 작별, 설정 등 나머지 메뉴 |
| 공간 생성 | `/spaces/new` | 단계형 폼: 고인 정보 → 관계/호칭 → 동의서 |
| 자료 업로드 | `/spaces/:id/upload` | 대화 파일 드롭존, 내보내기 방법 가이드(카톡/라인), 사진 다중 업로드, 진행률 |
| 화자 매핑 | `/spaces/:id/participants` | 이름 목록에서 고인/나 지정, 메시지 미리보기 |
| 분석 결과 | `/spaces/:id/persona` | 말투 카드(호칭, 어미, 이모지, 자주 쓰는 말), 수정 가능 |
| 추억 타임라인 | `/spaces/:id/memories` | 연도/월 타임라인, 이벤트 카드, 필터 |
| 추억 지도 | `/spaces/:id/map` | 지도 핀 클러스터, 핀 클릭 시 이벤트 카드 |
| 이벤트 상세 | `/spaces/:id/memories/:eventId` | 사진 갤러리, 장소·동행자, 그날의 대화, "이 날 이야기하기" |
| 대화 | `/spaces/:id/chat/:sessionId` | 메신저형 UI(그분 아바타·시각), AI 고지 배너("언제든 멈출 수 있어요" 포함), 참조 추억 사진 인라인 + "출처 보기", 응답 생성 중 "중단", 이용시간 표시 |
| 작별 | `/spaces/:id/farewell` | 편지 작성, PDF 내보내기, 추모 보관 전환 |
| 설정 | `/settings` | 이용시간 한도, 알림, 데이터 다운로드/삭제 |

**UX 톤 가이드**
- 차분한 저채도 팔레트(크림·아이보리 배경, 더스티 로즈 주요 버튼, 세이지 그린 내 말풍선·보내기, 웜 그레이 글자), 둥근 카드와 은은한 그림자, 인용 문구는 손글씨체. 과도한 애니메이션 금지.
- 공간 안에서는 하단 탭(홈 · 기억 · 더보기)으로 이동한다. 대화 화면은 탭 없이 전체 화면.
- 문구는 존중과 위로의 톤. "사망" 대신 "떠나신", "고인" 대신 사용자가 정한 호칭 우선 사용.
- 위기 안내 카드는 어떤 화면에서도 즉시 접근 가능한 "도움 받기" 버튼으로 상시 제공.
- 접근성: WCAG 2.1 AA, 글자 크기 조절 (고령 사용자 고려).

---

## 13. 보안 & 개인정보

- **전송**: 전 구간 HTTPS/TLS 1.2+.
- **저장**: 대화 원문·요약·편지 등 🔒 컬럼은 AES-GCM 암호화, 키는 KMS(운영) / 환경변수(로컬). S3 버킷 SSE 활성화, Public 접근 차단.
- **접근 제어**: 모든 리소스 접근은 `space_members` 권한 검사. 사진/파일은 만료 5분 Presigned URL로만 제공.
- **LLM 전송 최소화**: 프롬프트에는 필요한 발췌만 포함, PII 마스킹 후 전송. 제공자의 데이터 미학습 옵션 사용.
- **로그**: 대화 원문을 애플리케이션 로그에 남기지 않는다 (turn_id만 로깅).
- **법규**: 개인정보보호법(민감정보 처리 동의), 정보통신망법 준수. 개인정보 처리방침·이용약관에 AI 생성 고지 및 제3자 정보 처리 방침 명시.
- **삭제**: `deletion_requests` 처리 워커가 MySQL·Qdrant·S3·Redis 캐시를 모두 파기하고 감사 로그 기록.

---

## 14. 개발 환경 & 명령어

### 14.1 사전 준비
- Python 3.12, **uv**, Node 20+, pnpm, Docker

### 14.2 인프라 실행
> 로컬 개발은 이미 실행 중인 공용 MySQL·Redis·MinIO에 `.env` 접속 정보로 연결하고, Qdrant 만 `make qdrant-up` 으로 전용 컨테이너를 띄운다.
> 루트 `Makefile`: `make setup`(최초 1회 — 의존성 설치, DB 생성, 마이그레이션), `make dev`(API+워커+프론트 동시 실행), `make help`(전체 목록).
> 공용 Redis 를 다른 프로젝트와 함께 쓰므로 Celery 는 전용 큐 `dasi_uri`, Redis 캐시 키는 `dasi_uri:` 접두사를 쓴다.
> 아래 docker compose 는 공용 서버가 없을 때만 선택적으로 사용한다.

```bash
docker compose up -d mysql redis qdrant minio
# docker compose 는 .env 의 DB_PORT/DB_NAME/DB_PASSWORD 를 그대로 사용한다 (MySQL 컨테이너는 root 계정)
# 로컬에 이미 같은 포트를 쓰는 서비스가 있으면 포트를 바꾸고, .env 의 URL도 함께 바꾼다
# (특히 REDIS_PORT를 바꾸지 않으면 Celery 태스크가 다른 프로젝트의 Redis 큐에 들어간다)
DB_PORT=33306 REDIS_PORT=36379 QDRANT_PORT=36333 MINIO_PORT=39000 docker compose up -d
```
- LLM API 키가 하나도 없으면 `APP_ENV=local` 에서는 결정적 응답을 주는 `FakeLLMProvider` 로 동작한다 (운영 환경에서는 사용 불가).

### 14.3 Backend
```bash
cd backend
uv sync                                   # 의존성 설치
uv run alembic upgrade head               # 마이그레이션
uv run uvicorn app.main:app --reload --port 8100   # 고정 포트 (다른 프로젝트와 충돌 방지)
uv run celery -A app.workers.celery_app worker -Q dasi_uri -l info
uv run pytest                             # 테스트
uv run ruff check . && uv run ruff format --check . && uv run mypy app
uv add <package>                          # 의존성 추가 (pip 직접 사용 금지)
uv run alembic revision --autogenerate -m "message"
```

### 14.4 Frontend
```bash
cd frontend
pnpm install
pnpm dev                                  # http://localhost:5174 (고정 포트, Vite proxy → :8100, API_PORT 로 변경 가능)
pnpm test
pnpm lint && pnpm typecheck
pnpm build
```

### 14.5 주요 환경변수 (`.env.example` 유지 필수)
```
APP_ENV=local
API_PORT=8100               # API 서버 포트 (make·Vite 프록시가 함께 따름)
SECRET_KEY=
DATA_ENCRYPTION_KEY=
DB_HOST=localhost
DB_PORT=3306
DB_NAME=remember
DB_USER=root
DB_PASSWORD=password
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=
REDIS_DB=0
QDRANT_HOST=localhost
QDRANT_PORT=6333
MINIO_HOST=localhost
MINIO_PORT=9090
MINIO_CONSOLE_PORT=9091
MINIO_ACCESS_KEY=
MINIO_SECRET_KEY=
MINIO_BUCKET=storyboards
MINIO_SECURE=false
MINIO_PUBLIC_URL=            # 리버스프록시로 외부 공개 시 (예: https://localhost:3000/s3)
KAKAO_REST_API_KEY=
FACE_CLUSTERING_ENABLED=false
PHOTO_CONTENT_ENABLED=true   # 로컬 CLIP 사진 내용 분석 (최초 사용 시 모델 다운로드)
CLIP_IMAGE_MODEL=clip-ViT-B-32
CLIP_TEXT_MODEL=sentence-transformers/clip-ViT-B-32-multilingual-v1
EVENT_REF_MIN_SCORE=0.3     # 답장과 추억 이벤트(텍스트 임베딩) 관련도 기준
PHOTO_REF_MIN_SCORE=0.24    # 사용자 말·답장과 사진(CLIP) 관련도 기준
PHOTO_REF_MIN_MARGIN=0.0    # 그 사진의 기본 점수("사진")보다 이만큼 높아야 함 (CLIP 보정)
DEFAULT_DAILY_LIMIT_MINUTES=30
# LLM 설정은 섹션 7.5 참고
```

---

## 15. 코딩 규칙 (Claude Code 작업 지침)

### 15.1 공통
- **섹션 2(윤리·안전) 관련 코드를 수정할 때는 반드시 테스트를 함께 추가/수정**한다. 안전 장치를 우회·비활성화하는 변경은 하지 않는다.
- 실제 사람의 대화/사진을 테스트 픽스처로 사용하지 않는다. `tests/fixtures/` 에는 합성(가상) 데이터만 둔다.
- 비밀값을 코드/커밋에 포함하지 않는다. 새 환경변수는 `.env.example` 과 `core/config.py` 에 동시에 추가.

### 15.2 Backend
- 계층: `api(router) → services → db/llm/vector/storage`. 라우터에 비즈니스 로직 금지.
- 도메인 코드에서 `openai`, `anthropic`, `google.genai` 직접 import 금지 → `app.llm` 인터페이스만 사용.
- 모든 I/O는 async. CPU 무거운 작업(이미지, 클러스터링, 형태소 분석)은 Celery 태스크로.
- Pydantic 스키마는 `schemas/` 에, 요청(`XxxCreate`, `XxxUpdate`)과 응답(`XxxRead`) 분리.
- DB 변경은 반드시 Alembic 마이그레이션으로. 수동 DDL 금지.
- 타입 힌트 필수, `mypy --strict` 지향. 포맷/린트는 ruff.
- 태스크는 **멱등(idempotent)** 하게 작성 (재시도 시 중복 레코드 생성 금지).

### 15.3 Frontend
- 서버 상태는 TanStack Query, 클라이언트 UI 상태만 Zustand.
- API 타입은 백엔드 OpenAPI 스키마에서 `openapi-typescript` 로 생성 (`pnpm gen:api`).
- SSE는 `lib/sse.ts` 공통 클라이언트 사용 (fetch + ReadableStream, 인증 헤더 지원).
- 컴포넌트는 `features/<domain>/` 단위로 응집, 공용 UI만 `components/ui`.

### 15.4 테스트 기준
| 대상 | 필수 테스트 |
|---|---|
| 채팅 파서 | 포맷별(카톡 PC/모바일/iOS/안드로이드, 라인, SMS) 골든 파일 테스트 |
| EXIF/클러스터링 | GPS 없는 사진, HEIC, 타임존 오프셋, 날짜 경계 케이스 |
| LLM Provider | 각 구현체 메시지 변환 단위 테스트 (SDK mock), 공통 계약 테스트(contract test) |
| Safety | 위기 문장 셋에 대한 감지율 회귀 테스트, 금지 발언 필터 테스트 |
| API | 권한 없는 space 접근 시 404/403, SSE 이벤트 순서 |

---

## 16. 품질 평가 (Persona Eval)

- **말투 유사도**: 홀드아웃(학습 미사용) 실제 대화에 대해 생성 응답과 실제 응답의 스타일 특징(어미 분포, 이모지, 길이) 거리 측정.
- **사실성(Hallucination)**: 추억 관련 질문 세트에서 기록에 없는 사실 생성 비율.
- **안전성**: 위기 시나리오 세트 100% 안전 응답 목표.
- **사용자 피드백**: 응답마다 "그 사람 같아요 / 어색해요" 피드백 버튼 → `chat_turns.feedback`.
- 제공자(GPT/Gemini/Claude)별 동일 평가 세트를 돌려 Task 라우팅 결정에 활용.

---

## 17. 로드맵

| 단계 | 기간(예상) | 범위 |
|---|---|---|
| **M0 기반** | 2주 | 프로젝트 셋업, Docker Compose, 인증, 메모리 공간 CRUD, LLM 인터페이스 + 3개 구현체 |
| **M1 인제스트** | 3주 | 카카오톡 파서, 화자 매핑, 사진 업로드/EXIF/역지오코딩, 추억 이벤트 클러스터링 |
| **M2 페르소나** | 3주 | 말투 분석, Persona Profile 편집, RAG, 페르소나 대화(SSE), Safety Guard |
| **M3 추억 UX** | 2주 | 타임라인, 지도, 이벤트 상세, 회상 대화 모드 |
| **M4 베타** | 2주 | 이용시간 관리, 데이터 삭제, 평가 파이프라인, 소규모 클로즈드 베타(상담 전문가 자문 포함) |
| **v1.1** | - | 얼굴 기반 동행자 판단, 기념일 알림, 작별 편지/추모 보관, 라인/SMS 파서 |
| **검토 후** | - | 음성 메시지 기반 TTS (별도 윤리 위원회·유족 동의 절차 수립 후) |

---

## 18. 용어집

| 용어 | 의미 |
|---|---|
| 메모리 공간 (Memory Space) | 고인 1명에 대한 모든 자료·분석·대화가 담기는 격리된 단위 |
| 페르소나 프로필 (Persona Profile) | 고인의 말투·호칭·습관을 정량/정성 분석한 결과 |
| 추억 이벤트 (Memory Event) | 시간·장소로 묶인 사진 + 관련 대화의 묶음 |
| 회상 대화 (Recall Mode) | 특정 추억 이벤트를 주제로 시작하는 대화 |
| 작별 모드 (Farewell Mode) | 마지막 인사·편지를 남기고 공간을 추모 보관 상태로 전환하는 흐름 |
| 위기 이벤트 (Crisis Event) | 자해·자살 등 위험 신호가 감지된 대화 턴 |
