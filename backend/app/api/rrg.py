from fastapi import APIRouter, Query

from app.services.rrg import SECTOR_INDICES, get_sector_rrg

router = APIRouter(prefix="/api/rrg", tags=["rrg"])


@router.get("/indices")
async def list_sector_indices():
    return {"benchmark_default": "NIFTY 50", "sectors": SECTOR_INDICES}


@router.get("/sectors")
async def sector_rotation(
    benchmark: str = Query(default="NIFTY 50"),
    period: str = Query(default="1Y"),
    m: int = Query(default=14, ge=5, le=40),
    k: int = Query(default=10, ge=3, le=30),
    tail_len: int = Query(default=8, ge=2, le=20),
):
    return await get_sector_rrg(
        benchmark=benchmark,
        period=period,
        m=m,
        k=k,
        tail_len=tail_len,
    )
