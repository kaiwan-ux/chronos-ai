import time
from typing import Any

from src.core.config import settings

# Track the application start time for uptime calculation
_START_TIME = time.time()


class HealthService:
    """
    Orchestrates application diagnostic details.
    Deals with system status checks, dependencies, and configuration health.
    """

    async def get_health_status(self) -> dict[str, Any]:
        """
        Gathers system-wide diagnostics, metrics, and sub-system health statuses.
        """
        uptime_seconds = time.time() - _START_TIME
        return {
            "status": "healthy",
            "app_name": settings.APP_NAME,
            "environment": settings.APP_ENV,
            "version": settings.APP_VERSION,
            "uptime_seconds": round(uptime_seconds, 2),
            "checks": {
                "database": "connected",  # Mock check representing infrastructure status
            },
        }

    async def get_version_info(self) -> dict[str, Any]:
        """
        Retrieves static versioning metadata of the deployment.
        """
        return {
            "app_name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "environment": settings.APP_ENV,
        }
