from __future__ import annotations

import asyncio

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp


class TimeoutMiddleware(BaseHTTPMiddleware):
    """Abort requests that exceed *timeout* seconds and return HTTP 504."""

    def __init__(self, app: ASGIApp, timeout: float = 30.0) -> None:
        super().__init__(app)
        self.timeout = timeout

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        try:
            return await asyncio.wait_for(call_next(request), timeout=self.timeout)
        except TimeoutError:
            return JSONResponse(
                {
                    "error": {
                        "code": "REQUEST_TIMEOUT",
                        "message": "The request took too long to process.",
                    }
                },
                status_code=504,
            )
