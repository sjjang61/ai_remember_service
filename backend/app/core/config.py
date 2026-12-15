"""환경변수 기반 설정. 새 변수는 `.env.example` 과 이 파일에 동시에 추가한다 (CLAUDE.md 15.1)."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated, Any
from urllib.parse import quote

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_env: str = "local"
    secret_key: str = "change-me"
    data_encryption_key: str = ""
    # DB 접속 정보 — 접속 URL은 database_url 프로퍼티에서 조립한다
    db_host: str = "localhost"
    db_port: int = 3306
    db_name: str = "remember"
    db_user: str = "root"
    db_password: str = "password"
    # Redis 접속 정보 — 접속 URL은 redis_url 프로퍼티에서 조립한다
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""
    redis_db: int = 0
    # Qdrant 접속 정보 — 로컬은 `make qdrant-up` 으로 컨테이너 실행
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    # MinIO(S3 호환) 접속 정보 — 접속 URL은 minio_endpoint 프로퍼티에서 조립한다
    minio_host: str = "localhost"
    minio_port: int = 9000
    minio_console_port: int = 9001  # docker compose 에서만 사용
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_bucket: str = "remember-media"
    minio_secure: bool = False
    # 브라우저가 접근할 외부 공개 URL (리버스프록시 사용 시). 비우면 minio_endpoint 를 그대로 사용
    minio_public_url: str = ""
    kakao_rest_api_key: str = ""
    nominatim_user_agent: str = "dasi-uri-local"
    face_clustering_enabled: bool = False
    # 사진 내용 분석 (CLAUDE.md 8.3-4): 로컬 다국어 CLIP — 외부 전송 없음
    photo_content_enabled: bool = True
    clip_image_model: str = "clip-ViT-B-32"
    clip_text_model: str = "sentence-transformers/clip-ViT-B-32-multilingual-v1"
    # 대화 참조(refs) 확정 기준 (CLAUDE.md 9.1-[7])
    event_ref_min_score: float = 0.3
    photo_ref_min_score: float = 0.24
    photo_ref_min_margin: float = 0.0  # 사진별 기본 점수 대비 최소 차이
    default_daily_limit_minutes: int = 30
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    api_port: int = 8100  # 실행은 Makefile(uvicorn --port)이 이 값을 읽는다
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5174"])
    celery_task_always_eager: bool = False
    oauth_kakao_client_id: str = ""
    oauth_kakao_client_secret: str = ""
    oauth_google_client_id: str = ""
    oauth_google_client_secret: str = ""
    max_upload_bytes: int = 2 * 1024 * 1024 * 1024
    chat_rate_limit_per_minute: int = 12

    # LLM (CLAUDE.md 7.5)
    llm_default_provider: str = "claude"
    # CSV("claude,openai,gemini") 또는 JSON 배열 모두 허용
    llm_fallback_order: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["claude", "openai", "gemini"]
    )
    llm_task_routing: dict[str, str] = Field(default_factory=dict)
    openai_api_key: str = ""
    openai_chat_model: str = ""
    openai_embed_model: str = ""
    gemini_api_key: str = ""
    gemini_chat_model: str = ""
    gemini_embed_model: str = ""
    anthropic_api_key: str = ""
    claude_chat_model: str = ""
    embedding_dim: int = 1536

    @field_validator("llm_fallback_order", "cors_origins", mode="before")
    @classmethod
    def _split_csv(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)
            return [p.strip() for p in v.split(",") if p.strip()]
        return v

    @field_validator("llm_task_routing", mode="before")
    @classmethod
    def _parse_json(cls, v: Any) -> Any:
        if isinstance(v, str):
            return json.loads(v) if v.strip() else {}
        return v

    @property
    def database_url(self) -> str:
        """DB_* 값으로 SQLAlchemy async URL 생성 (비밀번호 특수문자는 자동 이스케이프)."""
        return self.make_database_url(self.db_name)

    def make_database_url(self, database: str | None) -> str:
        """database=None 이면 특정 DB 를 선택하지 않고 서버에만 접속하는 URL."""
        return URL.create(
            "mysql+asyncmy",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=database,
            query=self._db_query(),
        ).render_as_string(hide_password=False)

    def _db_query(self) -> dict[str, str]:
        query = {"charset": "utf8mb4"}
        if self.is_local:
            # MySQL 8 기본 인증(caching_sha2_password)은 TLS 없는 접속에서 서버 공개키 조회가 필요하다.
            # 공개키 조회는 중간자 공격에 취약하므로 로컬·테스트에서만 허용하고, 운영은 TLS 로 접속한다.
            query["allow_public_key_retrieval"] = "true"
        return query

    @property
    def redis_url(self) -> str:
        """REDIS_* 값으로 Redis URL 생성 (비밀번호 특수문자는 자동 이스케이프)."""
        auth = f":{quote(self.redis_password, safe='')}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def minio_endpoint(self) -> str:
        scheme = "https" if self.minio_secure else "http"
        return f"{scheme}://{self.minio_host}:{self.minio_port}"

    @property
    def qdrant_url(self) -> str:
        return f"http://{self.qdrant_host}:{self.qdrant_port}"

    @property
    def is_local(self) -> bool:
        return self.app_env in {"local", "test"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
