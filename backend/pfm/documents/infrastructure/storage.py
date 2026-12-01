"""Object storage adapters: S3-compatible (MinIO in development) and in-memory (tests)."""

from __future__ import annotations

from typing import Protocol

from django.conf import settings


class ObjectStore(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...


class MemoryObjectStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, data: bytes) -> None:
        self.objects[key] = data

    def get(self, key: str) -> bytes:
        return self.objects[key]


class S3ObjectStore:  # pragma: no cover - exercised against MinIO in CI, skipped without it
    def __init__(self) -> None:
        import boto3  # type: ignore[import-untyped]  # imported lazily: only needed when real storage is in use

        self._bucket = settings.S3_BUCKET
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY_ID,
            aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        )

    def put(self, key: str, data: bytes) -> None:
        self._client.put_object(Bucket=self._bucket, Key=key, Body=data)

    def get(self, key: str) -> bytes:
        body: bytes = self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()
        return body


_store: ObjectStore | None = None


def get_store() -> ObjectStore:
    global _store
    if _store is None:
        _store = MemoryObjectStore() if settings.STORAGE_BACKEND == "memory" else S3ObjectStore()
    return _store


def set_store(store: ObjectStore | None) -> None:
    """Replace the store (tests); None makes the next call build it from settings."""
    global _store
    _store = store
