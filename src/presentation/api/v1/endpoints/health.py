from fastapi import APIRouter, Depends

from src.application.services.health_service import HealthService
from src.presentation.schemas import HealthStatusResponse, VersionResponse

router = APIRouter()


def get_health_service() -> HealthService:
    """
    Dependency provider supplying an instance of HealthService.
    """
    return HealthService()


@router.get(
    "/health",
    response_model=HealthStatusResponse,
    summary="Perform Health Check Check",
    description="Evaluates operational capacity of backend components and dependencies.",
)
async def get_health(
    service: HealthService = Depends(get_health_service),
) -> HealthStatusResponse:
    status_details = await service.get_health_status()
    return HealthStatusResponse(**status_details)


@router.get(
    "/version",
    response_model=VersionResponse,
    summary="Retrieve Active API Version",
    description="Reads current release tag and target operating environment.",
)
async def get_version(
    service: HealthService = Depends(get_health_service),
) -> VersionResponse:
    version_details = await service.get_version_info()
    return VersionResponse(**version_details)
