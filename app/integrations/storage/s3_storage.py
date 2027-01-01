import asyncio
from typing import Any

import boto3
from botocore.config import Config


class S3Storage:
    """Amazon S3. Credentials come from the default AWS chain, such as a task role."""

    def __init__(self, *, bucket: str, region: str, **client_options: Any) -> None:
        self._bucket = bucket
        self._encryption = {"ServerSideEncryption": "AES256"} if not client_options else {}
        self._client = boto3.client(
            "s3",
            region_name=region,
            config=Config(
                connect_timeout=5,
                read_timeout=60,
                retries={"max_attempts": 3, "mode": "standard"},
                s3={"addressing_style": "path"} if client_options else {},
            ),
            **client_options,
        )

    async def put(self, key: str, data: bytes, *, content_type: str) -> None:
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            **self._encryption,
        )

    async def get(self, key: str) -> bytes:
        def _read() -> bytes:
            return self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()

        return await asyncio.to_thread(_read)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._client.delete_object, Bucket=self._bucket, Key=key)
