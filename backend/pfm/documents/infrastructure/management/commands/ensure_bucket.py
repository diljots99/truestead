"""Create the document bucket if it is missing, on any S3-compatible store."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create S3_BUCKET if it does not exist."

    def handle(self, *args: Any, **options: Any) -> None:
        if settings.STORAGE_BACKEND == "azure":
            self._azure()
            return
        if settings.STORAGE_BACKEND != "s3":
            self.stdout.write("Documents are not stored in S3; nothing to create.")
            return
        import boto3  # type: ignore[import-untyped]
        from botocore.exceptions import ClientError  # type: ignore[import-untyped]

        region = settings.S3_REGION or None
        client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL or None,
            region_name=region,
            aws_access_key_id=settings.S3_ACCESS_KEY_ID or None,
            aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY or None,
        )
        try:
            client.head_bucket(Bucket=settings.S3_BUCKET)
        except ClientError as error:
            # Only a missing bucket is created; refused keys must be reported as what they are.
            if error.response["Error"]["Code"] not in {"404", "NoSuchBucket"}:
                raise
            options_ = (
                {"CreateBucketConfiguration": {"LocationConstraint": region}}
                if region and region != "us-east-1"
                else {}
            )
            client.create_bucket(Bucket=settings.S3_BUCKET, **options_)
            self.stdout.write(f"Created the bucket {settings.S3_BUCKET}.")

    def _azure(self) -> None:
        from azure.core.exceptions import ResourceExistsError
        from azure.storage.blob import BlobServiceClient

        service = BlobServiceClient.from_connection_string(settings.AZURE_STORAGE_CONNECTION_STRING)
        try:
            service.create_container(settings.AZURE_CONTAINER)
            self.stdout.write(f"Created the container {settings.AZURE_CONTAINER}.")
        except ResourceExistsError:
            pass
