"""Shared pytest fixtures and markers."""

import pytest


def _docker_available() -> bool:
    """Return True if the Docker daemon is reachable."""
    try:
        import docker

        docker.from_env(timeout=3).ping()
        return True
    except Exception:
        return False


requires_docker = pytest.mark.skipif(
    not _docker_available(),
    reason="Docker daemon not available — skipping integration test",
)
