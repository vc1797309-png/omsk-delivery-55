from __future__ import annotations

import io
import os
import uuid
from pathlib import Path

import boto3
from PIL import Image, UnidentifiedImageError

from .config import ALLOWED_IMAGE_TYPES, MAX_PROOF_BYTES, STATIC_DIR, UPLOAD_DIR

S3_KEYS = ("S3_ENDPOINT_URL", "S3_BUCKET", "S3_ACCESS_KEY", "S3_SECRET_KEY")


class StorageConfigurationError(RuntimeError):
    pass


def _s3_settings() -> dict[str, str] | None:
    values = {key: os.getenv(key, "").strip() for key in S3_KEYS}
    configured = [bool(value) for value in values.values()]
    if os.getenv("GCS_BUCKET", "").strip() and any(configured):
        raise StorageConfigurationError(
            "Выберите одно хранилище: задайте GCS_BUCKET или полный набор настроек S3."
        )
    if any(configured) and not all(configured):
        raise StorageConfigurationError(
            "Для S3 нужно задать S3_ENDPOINT_URL, S3_BUCKET, S3_ACCESS_KEY и S3_SECRET_KEY."
        )
    if not any(configured):
        return None
    return values


def validate_image(data: bytes) -> str:
    if not data:
        raise ValueError("Файл пуст.")
    if len(data) > MAX_PROOF_BYTES:
        raise ValueError("Размер фото не должен превышать 8 МБ.")
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
            image_type = image.format or ""
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("Загрузите корректное фото JPEG, PNG или WebP.") from exc
    if image_type not in ALLOWED_IMAGE_TYPES:
        raise ValueError("Поддерживаются только JPEG, PNG и WebP.")
    return ALLOWED_IMAGE_TYPES[image_type]


def _s3_client(settings: dict[str, str]):
    return boto3.client(
        "s3",
        endpoint_url=settings["S3_ENDPOINT_URL"],
        aws_access_key_id=settings["S3_ACCESS_KEY"],
        aws_secret_access_key=settings["S3_SECRET_KEY"],
        region_name=os.getenv("S3_REGION", "us-east-1"),
    )


def _gcs_bucket_name() -> str:
    return os.getenv("GCS_BUCKET", "").strip()


def _gcs_bucket():
    from google.cloud import storage

    return storage.Client().bucket(_gcs_bucket_name())


def save_proof(data: bytes, content_type: str) -> tuple[str, str]:
    settings = _s3_settings()
    extension = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}[content_type]
    key = f"proofs/{uuid.uuid4().hex}.{extension}"
    if _gcs_bucket_name():
        _gcs_bucket().blob(key).upload_from_string(data, content_type=content_type)
        return "gcs", key
    if settings:
        _s3_client(settings).put_object(
            Bucket=settings["S3_BUCKET"],
            Key=key,
            Body=data,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )
        return "s3", key
    target = UPLOAD_DIR / key
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return "local", key


def read_proof(storage_backend: str, key: str) -> tuple[bytes, str]:
    if storage_backend == "static":
        root = STATIC_DIR.resolve()
        target = (root / key).resolve()
        if root not in target.parents:
            raise FileNotFoundError("Недопустимый путь к демонстрационному фото.")
        data = target.read_bytes()
        content_type = "image/webp" if target.suffix.lower() == ".webp" else "image/jpeg"
        return data, content_type
    if storage_backend == "s3":
        settings = _s3_settings()
        if not settings:
            raise StorageConfigurationError("Настройки S3 недоступны.")
        obj = _s3_client(settings).get_object(Bucket=settings["S3_BUCKET"], Key=key)
        return obj["Body"].read(), obj.get("ContentType", "application/octet-stream")
    if storage_backend == "gcs":
        if not _gcs_bucket_name():
            raise StorageConfigurationError("Настройки Google Cloud Storage недоступны.")
        blob = _gcs_bucket().blob(key)
        data = blob.download_as_bytes()
        content_type = blob.content_type or "application/octet-stream"
        return data, content_type
    if storage_backend == "local":
        root = UPLOAD_DIR.resolve()
        target = (root / key).resolve()
        if root not in target.parents:
            raise FileNotFoundError("Недопустимый путь к фото.")
        data = target.read_bytes()
        content_type = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}.get(
            target.suffix.lower().lstrip("."), "application/octet-stream"
        )
        return data, content_type
    raise FileNotFoundError("Неизвестный способ хранения фото.")
