import asyncio

from botocore.exceptions import ClientError

from app.core.config import Settings
from app.integrations.storage.s3_storage import S3Storage


class MinioStorage(S3Storage):
    """MinIO or any other S3-compatible server. Creates its bucket on first write."""

    def __init__(self, settings: Settings) -> None:
        scheme = "https" if settings.minio_secure else "http"
        super().__init__(
            bucket=settings.minio_bucket,
            region=settings.aws_region,
            endpoint_url=f"{scheme}://{settings.minio_endpoint}",
            aws_access_key_id=settings.minio_access_key,
            aws_secret_access_key=settings.minio_secret_key.get_secret_value(),
        )

    async def put(self, key: str, data: bytes, *, content_type: str) -> None:
        try:
            await super().put(key, data, content_type=content_type)
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "NoSuchBucket":
                raise
            await asyncio.to_thread(self._client.create_bucket, Bucket=self._bucket)
            await super().put(key, data, content_type=content_type)
