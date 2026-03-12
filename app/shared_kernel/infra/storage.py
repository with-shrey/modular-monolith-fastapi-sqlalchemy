from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from opentelemetry import metrics, trace

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

_tracer = trace.get_tracer(__name__)
_meter = metrics.get_meter(__name__)
_upload_duration = _meter.create_histogram(
    "storage.upload.duration",
    unit="s",
    description="Duration of object storage upload operations",
)


@runtime_checkable
class StorageClient(Protocol):
    """Abstract storage client supporting MinIO (dev) and AWS S3 (prod)."""

    async def upload(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> str:
        """Upload object and return a pre-signed GET URL."""
        ...

    async def download_url(self, bucket: str, key: str, expires_in: int = 3600) -> str:
        """Return a pre-signed GET URL valid for expires_in seconds."""
        ...

    async def delete(self, bucket: str, key: str) -> None:
        """Delete an object from storage."""
        ...

    async def exists(self, bucket: str, key: str) -> bool:
        """Return True if the object exists."""
        ...


class S3StorageClient:
    """Storage client backed by aiobotocore (MinIO locally, AWS S3 in prod).

    Wraps each operation in an OTEL manual span with storage.* attributes
    and records a histogram metric for upload duration.
    """

    def __init__(
        self,
        endpoint_url: str | None,
        access_key_id: str,
        secret_access_key: str,
        region: str = "us-east-1",
    ) -> None:
        self._endpoint_url = endpoint_url
        self._access_key_id = access_key_id
        self._secret_access_key = secret_access_key
        self._region = region

    @asynccontextmanager
    async def _client(self) -> AsyncIterator[Any]:
        import aiobotocore.session as aio_session

        session = aio_session.get_session()
        kwargs: dict[str, Any] = dict(
            service_name="s3",
            aws_access_key_id=self._access_key_id,
            aws_secret_access_key=self._secret_access_key,
            region_name=self._region,
        )
        if self._endpoint_url:
            kwargs["endpoint_url"] = self._endpoint_url
        async with session.create_client(**kwargs) as client:
            yield client

    async def upload(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> str:
        import time

        with _tracer.start_as_current_span("storage.upload") as span:
            span.set_attribute("storage.bucket", bucket)
            span.set_attribute("storage.key", key)
            span.set_attribute("storage.content_type", content_type)
            span.set_attribute("storage.bytes", len(data))
            t0 = time.monotonic()
            async with self._client() as client:
                await client.put_object(
                    Bucket=bucket,
                    Key=key,
                    Body=data,
                    ContentType=content_type,
                    Metadata=metadata or {},
                )
            elapsed = time.monotonic() - t0
            _upload_duration.record(elapsed, {"bucket": bucket})
        return await self.download_url(bucket, key)

    async def download_url(self, bucket: str, key: str, expires_in: int = 3600) -> str:
        with _tracer.start_as_current_span("storage.presign") as span:
            span.set_attribute("storage.bucket", bucket)
            span.set_attribute("storage.key", key)
            async with self._client() as client:
                result: str = await client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": bucket, "Key": key},
                    ExpiresIn=expires_in,
                )
                return result

    async def delete(self, bucket: str, key: str) -> None:
        with _tracer.start_as_current_span("storage.delete") as span:
            span.set_attribute("storage.bucket", bucket)
            span.set_attribute("storage.key", key)
            async with self._client() as client:
                await client.delete_object(Bucket=bucket, Key=key)

    async def exists(self, bucket: str, key: str) -> bool:
        with _tracer.start_as_current_span("storage.exists") as span:
            span.set_attribute("storage.bucket", bucket)
            span.set_attribute("storage.key", key)
            try:
                async with self._client() as client:
                    await client.head_object(Bucket=bucket, Key=key)
                return True
            except Exception as e:
                if "404" in str(e) or "NoSuchKey" in str(e) or "Not Found" in str(e):
                    return False
                raise

    async def ensure_bucket(self, bucket: str) -> None:
        """Create bucket if it does not exist (used in lifespan startup)."""
        async with self._client() as client:
            try:
                await client.head_bucket(Bucket=bucket)
            except Exception:
                await client.create_bucket(Bucket=bucket)
