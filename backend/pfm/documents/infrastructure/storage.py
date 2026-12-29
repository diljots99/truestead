"""Object storage adapters: S3-compatible (MinIO in development) and in-memory (tests)."""

from __future__ import annotations

import contextlib
import time
from typing import Protocol

from django.conf import settings


class ObjectStore(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def exists(self, key: str) -> bool: ...
    def list_objects(self) -> list[tuple[str, float]]: ...


class MemoryObjectStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.stored_at: dict[str, float] = {}

    def put(self, key: str, data: bytes) -> None:
        self.objects[key] = data
        self.stored_at[key] = time.time()

    def get(self, key: str) -> bytes:
        return self.objects[key]

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)
        self.stored_at.pop(key, None)

    def exists(self, key: str) -> bool:
        return key in self.objects

    def list_objects(self) -> list[tuple[str, float]]:
        """(key, stored-at epoch seconds) of every object, for the orphan sweep."""
        return [(k, self.stored_at.get(k, 0.0)) for k in self.objects]


class S3ObjectStore:  # pragma: no cover - exercised against MinIO in CI, skipped without it
    def __init__(self) -> None:
        import boto3  # type: ignore[import-untyped]  # imported lazily: only needed when real storage is in use

        self._bucket = settings.S3_BUCKET
        self._client = boto3.client(
            "s3",
            # Empty means "work it out": AWS's own endpoint, and the machine's or role's keys.
            endpoint_url=settings.S3_ENDPOINT_URL or None,
            region_name=settings.S3_REGION or None,
            aws_access_key_id=settings.S3_ACCESS_KEY_ID or None,
            aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY or None,
        )

    @classmethod
    def for_backup(cls) -> S3ObjectStore:
        """The second, off-site location (BACKUP_S3_*)."""
        self = cls.__new__(cls)
        import boto3

        self._bucket = settings.BACKUP_S3_BUCKET
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.BACKUP_S3_ENDPOINT_URL or None,
            aws_access_key_id=settings.BACKUP_S3_ACCESS_KEY_ID,
            aws_secret_access_key=settings.BACKUP_S3_SECRET_ACCESS_KEY,
        )
        return self

    def put(self, key: str, data: bytes) -> None:
        self._client.put_object(Bucket=self._bucket, Key=key, Body=data)

    def get(self, key: str) -> bytes:
        body: bytes = self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()
        return body

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=key)

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError  # type: ignore[import-untyped]

        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
        except ClientError:
            return False
        return True

    def list_objects(self) -> list[tuple[str, float]]:
        out: list[tuple[str, float]] = []
        for page in self._client.get_paginator("list_objects_v2").paginate(Bucket=self._bucket):
            out += [(o["Key"], o["LastModified"].timestamp()) for o in page.get("Contents", [])]
        return out


class AzureBlobStore:  # pragma: no cover - exercised against Azurite in the deploy test
    def __init__(self) -> None:
        from azure.storage.blob import BlobServiceClient  # imported lazily, like boto3

        service = BlobServiceClient.from_connection_string(settings.AZURE_STORAGE_CONNECTION_STRING)
        self.container = service.get_container_client(settings.AZURE_CONTAINER)

    def put(self, key: str, data: bytes) -> None:
        self.container.upload_blob(key, data, overwrite=True)

    def get(self, key: str) -> bytes:
        body: bytes = self.container.download_blob(key).readall()
        return body

    def delete(self, key: str) -> None:
        from azure.core.exceptions import ResourceNotFoundError

        # Deleting what is already gone succeeds, as it does on S3.
        with contextlib.suppress(ResourceNotFoundError):
            self.container.delete_blob(key)

    def exists(self, key: str) -> bool:
        return bool(self.container.get_blob_client(key).exists())

    def list_objects(self) -> list[tuple[str, float]]:
        return [(b.name, b.last_modified.timestamp()) for b in self.container.list_blobs()]


_store: ObjectStore | None = None


def get_store() -> ObjectStore:
    global _store
    if _store is None:
        backends: dict[str, type[ObjectStore]] = {
            "memory": MemoryObjectStore,
            "azure": AzureBlobStore,
        }
        _store = backends.get(settings.STORAGE_BACKEND, S3ObjectStore)()
    return _store


def set_store(store: ObjectStore | None) -> None:
    """Replace the store (tests); None makes the next call build it from settings."""
    global _store
    _store = store
