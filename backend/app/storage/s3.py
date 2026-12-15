"""S3/MinIO 래퍼. 파일은 만료 5분 Presigned URL로만 제공한다 (CLAUDE.md 13)."""

from __future__ import annotations

import asyncio
import contextlib
from typing import Any, Protocol
from urllib.parse import urlsplit

from app.core.config import get_settings

PRESIGN_EXPIRES = 300


def space_prefix(space_id: int) -> str:
    return f"spaces/{space_id}/"


class ObjectStorage(Protocol):
    async def presign_put(self, key: str, content_type: str) -> str: ...
    async def presign_get(self, key: str) -> str: ...
    async def get(self, key: str) -> bytes: ...
    async def put(self, key: str, data: bytes, content_type: str) -> None: ...
    async def size(self, key: str) -> int | None: ...
    async def delete_prefix(self, prefix: str) -> int: ...


class S3Storage:
    def __init__(self) -> None:
        import boto3
        from botocore.config import Config

        s = get_settings()
        self.bucket = s.minio_bucket
        self.public_url = s.minio_public_url.rstrip("/")
        self.client: Any = boto3.client(
            "s3",
            endpoint_url=s.minio_endpoint,
            aws_access_key_id=s.minio_access_key or None,
            aws_secret_access_key=s.minio_secret_key or None,
            region_name="us-east-1",  # MinIO 기본 리전
            # path-style(/bucket/key) — MinIO 및 공개 URL 치환에 필요
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def _to_public(self, url: str) -> str:
        """presigned URL 의 origin 을 MINIO_PUBLIC_URL 로 바꾼다.

        서명은 내부 주소(MINIO_HOST:MINIO_PORT) 기준이므로, 리버스프록시는 경로 접두사를 제거하고
        Host 헤더를 내부 주소로 설정해 MinIO 에 전달해야 한다.
        """
        if not self.public_url:
            return url
        parts = urlsplit(url)
        return f"{self.public_url}{parts.path}" + (f"?{parts.query}" if parts.query else "")

    def ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except Exception:
            self.client.create_bucket(Bucket=self.bucket)
        # Public 접근 차단 — MinIO는 이 API 미지원(기본 private)이므로 실패는 무시
        with contextlib.suppress(Exception):
            self.client.put_public_access_block(
                Bucket=self.bucket,
                PublicAccessBlockConfiguration={
                    "BlockPublicAcls": True,
                    "IgnorePublicAcls": True,
                    "BlockPublicPolicy": True,
                    "RestrictPublicBuckets": True,
                },
            )

    async def presign_put(self, key: str, content_type: str) -> str:
        url: str = await asyncio.to_thread(
            self.client.generate_presigned_url,
            "put_object",
            Params={"Bucket": self.bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=PRESIGN_EXPIRES,
        )
        return self._to_public(url)

    async def presign_get(self, key: str) -> str:
        url: str = await asyncio.to_thread(
            self.client.generate_presigned_url,
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=PRESIGN_EXPIRES,
        )
        return self._to_public(url)

    async def get(self, key: str) -> bytes:
        obj = await asyncio.to_thread(self.client.get_object, Bucket=self.bucket, Key=key)
        return await asyncio.to_thread(obj["Body"].read)

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        params: dict[str, Any] = {
            "Bucket": self.bucket,
            "Key": key,
            "Body": data,
            "ContentType": content_type,
        }
        if not get_settings().is_local:
            params["ServerSideEncryption"] = "AES256"  # 운영 S3: SSE 활성화
        await asyncio.to_thread(self.client.put_object, **params)

    async def size(self, key: str) -> int | None:
        try:
            head = await asyncio.to_thread(self.client.head_object, Bucket=self.bucket, Key=key)
            return int(head["ContentLength"])
        except Exception:
            return None

    async def delete_prefix(self, prefix: str) -> int:
        def _run() -> int:
            n = 0
            paginator = self.client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
                if keys:
                    self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": keys})
                    n += len(keys)
            return n

        return await asyncio.to_thread(_run)


class InMemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def presign_put(self, key: str, content_type: str) -> str:
        return f"memory://put/{key}"

    async def presign_get(self, key: str) -> str:
        return f"memory://get/{key}"

    async def get(self, key: str) -> bytes:
        return self.objects[key]

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = data

    async def size(self, key: str) -> int | None:
        return len(self.objects[key]) if key in self.objects else None

    async def delete_prefix(self, prefix: str) -> int:
        keys = [k for k in self.objects if k.startswith(prefix)]
        for k in keys:
            del self.objects[k]
        return len(keys)


_storage: ObjectStorage | None = None


def get_storage() -> ObjectStorage:
    global _storage
    if _storage is None:
        _storage = S3Storage()
    return _storage


def set_storage(storage: ObjectStorage) -> None:
    global _storage
    _storage = storage
