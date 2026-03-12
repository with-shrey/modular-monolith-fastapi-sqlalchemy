from __future__ import annotations

# Request ID is handled by asgi-correlation-id's CorrelationIdMiddleware.
# This module re-exports it for convenient import from the gateway package.
from asgi_correlation_id import CorrelationIdMiddleware

__all__ = ["CorrelationIdMiddleware"]
