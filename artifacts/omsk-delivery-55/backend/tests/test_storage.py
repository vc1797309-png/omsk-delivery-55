import sys
from types import ModuleType
from unittest.mock import MagicMock, patch

import pytest

from app import storage


def clear_s3_settings(monkeypatch):
    for key in storage.S3_KEYS:
        monkeypatch.delenv(key, raising=False)


def mocked_gcs_modules(client):
    google_module = ModuleType("google")
    google_module.__path__ = []
    cloud_module = ModuleType("google.cloud")
    cloud_module.__path__ = []
    storage_module = ModuleType("google.cloud.storage")
    storage_module.Client = MagicMock(return_value=client)
    cloud_module.storage = storage_module
    return {
        "google": google_module,
        "google.cloud": cloud_module,
        "google.cloud.storage": storage_module,
    }, storage_module


def test_gcs_upload_uses_application_default_credentials(monkeypatch):
    clear_s3_settings(monkeypatch)
    monkeypatch.setenv("GCS_BUCKET", "private-delivery-bucket")
    client = MagicMock()
    modules, _ = mocked_gcs_modules(client)

    with patch.dict(sys.modules, modules):
        backend, key = storage.save_proof(b"image-bytes", "image/jpeg")

    assert backend == "gcs"
    assert key.startswith("proofs/") and key.endswith(".jpg")
    blob = client.bucket.return_value.blob.return_value
    client.bucket.assert_called_once_with("private-delivery-bucket")
    blob.upload_from_string.assert_called_once_with(
        b"image-bytes",
        content_type="image/jpeg",
    )


def test_gcs_read_returns_stored_bytes_and_content_type(monkeypatch):
    clear_s3_settings(monkeypatch)
    monkeypatch.setenv("GCS_BUCKET", "private-delivery-bucket")
    client = MagicMock()
    blob = client.bucket.return_value.blob.return_value
    blob.download_as_bytes.return_value = b"stored-image"
    blob.content_type = "image/webp"
    modules, _ = mocked_gcs_modules(client)

    with patch.dict(sys.modules, modules):
        data, content_type = storage.read_proof("gcs", "proofs/example.webp")

    assert data == b"stored-image"
    assert content_type == "image/webp"
    client.bucket.assert_called_once_with("private-delivery-bucket")
    client.bucket.return_value.blob.assert_called_once_with("proofs/example.webp")


def test_gcs_and_s3_settings_cannot_be_mixed(monkeypatch):
    monkeypatch.setenv("GCS_BUCKET", "private-delivery-bucket")
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://example.invalid")

    with pytest.raises(storage.StorageConfigurationError, match="Выберите одно хранилище"):
        storage._s3_settings()
