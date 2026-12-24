from fastapi import APIRouter

from app.core.cache import cache
from app.services.nse_service import nse_service

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/status")
async def market_status():
    return await nse_service.get_market_status()


@router.get("/cache-stats")
async def cache_stats():
    return cache.stats()


@router.post("/cache-clear")
async def cache_clear():
    removed = await cache.invalidate()
    return {"cleared": removed}
