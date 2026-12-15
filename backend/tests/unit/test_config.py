"""환경변수 → 접속 URL 조립 테스트."""

from __future__ import annotations

from sqlalchemy.engine import make_url

from app.core.config import Settings


def _s(**kw: object) -> Settings:
    return Settings(_env_file=None, **kw)  # type: ignore[arg-type]


def test_database_url_from_parts_escapes_password() -> None:
    url = make_url(
        _s(db_host="db", db_port=3307, db_name="remember", db_user="root", db_password="p@ss:/#").database_url
    )
    assert (url.host, url.port, url.database, url.username, url.password) == (
        "db",
        3307,
        "remember",
        "root",
        "p@ss:/#",
    )
    assert url.query["charset"] == "utf8mb4"


def test_server_only_url_has_no_database() -> None:
    assert make_url(_s().make_database_url(None)).database is None


def test_public_key_retrieval_only_in_local() -> None:
    assert make_url(_s(app_env="local").database_url).query.get("allow_public_key_retrieval") == "true"
    assert "allow_public_key_retrieval" not in make_url(_s(app_env="production").database_url).query


def test_redis_url_from_parts() -> None:
    assert _s().redis_url == "redis://localhost:6379/0"
    assert _s(redis_password="a@b", redis_db=3).redis_url == "redis://:a%40b@localhost:6379/3"


def test_minio_endpoint_from_parts() -> None:
    assert _s(minio_host="minio", minio_port=9090).minio_endpoint == "http://minio:9090"
    assert _s(minio_secure=True).minio_endpoint == "https://localhost:9000"


async def test_presigned_url_uses_public_url() -> None:
    from app.core.config import get_settings
    from app.storage.s3 import S3Storage

    get_settings.cache_clear()
    import os

    os.environ.update(MINIO_PORT="9090", MINIO_ACCESS_KEY="k", MINIO_SECRET_KEY="s", MINIO_BUCKET="b")
    try:
        os.environ["MINIO_PUBLIC_URL"] = "https://example.test/s3/"
        get_settings.cache_clear()
        url = await S3Storage().presign_get("spaces/1/a.jpg")
        assert url.startswith("https://example.test/s3/b/spaces/1/a.jpg?")
        assert "X-Amz-Signature=" in url

        os.environ["MINIO_PUBLIC_URL"] = ""
        get_settings.cache_clear()
        assert (await S3Storage().presign_put("spaces/1/a.jpg", "image/jpeg")).startswith(
            "http://localhost:9090/b/spaces/1/a.jpg?"
        )
    finally:
        for k in ("MINIO_PORT", "MINIO_ACCESS_KEY", "MINIO_SECRET_KEY", "MINIO_BUCKET", "MINIO_PUBLIC_URL"):
            os.environ.pop(k, None)
        get_settings.cache_clear()


def test_qdrant_url_from_parts() -> None:
    assert _s(qdrant_host="q", qdrant_port=6334).qdrant_url == "http://q:6334"
