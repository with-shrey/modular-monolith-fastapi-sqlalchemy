"""Integration tests for S3StorageClient using testcontainers[minio]."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from collections.abc import Generator

pytestmark = pytest.mark.skipif(
    __import__("subprocess").run(["docker", "info"], capture_output=True, timeout=5).returncode
    != 0,
    reason="Docker not available",
)


@pytest.fixture(scope="module")
def minio_client() -> Generator[Any, None, None]:
    from testcontainers.minio import MinioContainer

    with MinioContainer("minio/minio:latest") as minio:
        from app.shared_kernel.infra.storage import S3StorageClient

        client = S3StorageClient(
            endpoint_url=minio.get_url(),
            access_key_id=minio.access_key,
            secret_access_key=minio.secret_key,
            region="us-east-1",
        )
        yield client, minio


async def test_upload_and_exists(minio_client: Any) -> None:
    client, _ = minio_client
    await client.ensure_bucket("test-bucket")
    url = await client.upload("test-bucket", "test/hello.txt", b"hello world", "text/plain")
    assert url
    assert await client.exists("test-bucket", "test/hello.txt")


async def test_delete(minio_client: Any) -> None:
    client, _ = minio_client
    await client.ensure_bucket("test-bucket")
    await client.upload("test-bucket", "test/delete-me.txt", b"bye", "text/plain")
    assert await client.exists("test-bucket", "test/delete-me.txt")
    await client.delete("test-bucket", "test/delete-me.txt")
    assert not await client.exists("test-bucket", "test/delete-me.txt")


async def test_missing_object_not_exists(minio_client: Any) -> None:
    client, _ = minio_client
    await client.ensure_bucket("test-bucket")
    assert not await client.exists("test-bucket", "nonexistent/object.txt")


async def test_presigned_url(minio_client: Any) -> None:
    client, _ = minio_client
    await client.ensure_bucket("test-bucket")
    await client.upload("test-bucket", "test/presign.txt", b"data", "text/plain")
    url = await client.download_url("test-bucket", "test/presign.txt", expires_in=300)
    assert "presign.txt" in url
