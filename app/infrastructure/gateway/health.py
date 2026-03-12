from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(tags=["system"])


async def _check_postgres(request: Request) -> dict[str, Any]:
    from sqlalchemy import text

    try:
        async with request.app.state.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ok"}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}


async def _check_redis(request: Request) -> dict[str, Any]:
    try:
        await request.app.state.redis_client.ping()
        return {"status": "ok"}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}


async def _check_storage(request: Request) -> dict[str, Any]:
    from app.settings import get_settings

    settings = get_settings()
    if not settings.storage_endpoint_url:
        # No local endpoint configured (e.g. AWS S3 in prod) — skip
        return {"status": "skipped"}
    try:
        import aiobotocore.session as aio_session

        session = aio_session.get_session()
        async with session.create_client(
            "s3",
            endpoint_url=settings.storage_endpoint_url,
            aws_access_key_id=settings.storage_access_key_id,
            aws_secret_access_key=settings.storage_secret_access_key,
            region_name=settings.storage_region,
        ) as client:
            await client.list_buckets()
        return {"status": "ok"}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}


@router.get("/health")
async def health(request: Request) -> JSONResponse:
    from app.settings import get_settings

    settings = get_settings()

    postgres, redis, storage = await asyncio.gather(
        _check_postgres(request),
        _check_redis(request),
        _check_storage(request),
    )

    checks = {"postgres": postgres, "redis": redis, "storage": storage}

    # Storage is non-critical when skipped (AWS S3 path)
    critical_statuses = [postgres["status"], redis["status"]]
    overall = "error" if "error" in critical_statuses else "ok"

    return JSONResponse(
        {"status": overall, "version": settings.app_version, "checks": checks},
        status_code=503 if overall == "error" else 200,
    )
