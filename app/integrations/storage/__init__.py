from app.core.config import Settings
from app.integrations.storage.base import ObjectStorage


def create_storage(settings: Settings) -> ObjectStorage:
    match settings.object_storage_provider:
        case "s3":
            from app.integrations.storage.s3_storage import S3Storage

            return S3Storage(bucket=settings.s3_bucket, region=settings.aws_region)
        case "minio":
            from app.integrations.storage.minio_storage import MinioStorage

            return MinioStorage(settings)
        case _:
            from app.integrations.storage.local_storage import LocalStorage

            return LocalStorage(settings.local_storage_path)
