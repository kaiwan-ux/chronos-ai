from fastapi import APIRouter

from src.presentation.api.v1.router import router as v1_router

router = APIRouter()

# Mount API V1 router. Full path prefixes will resolve as /api/v1/...
router.include_router(v1_router, prefix="/v1")
