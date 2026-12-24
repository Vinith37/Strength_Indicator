from typing import Optional
from fastapi import APIRouter, Query

from app.services.nse_service import nse_service

router = APIRouter(prefix="/api/fno", tags=["fno"])


@router.get("/underlyings")
async def list_underlyings():
    return await nse_service.get_fno_underlyings()


@router.get("/expiries/{symbol}")
async def get_expiries(symbol: str):
    return await nse_service.get_fno_expiries(symbol)


@router.get("/option-chain/{symbol}")
async def get_option_chain(
    symbol: str,
    expiry: Optional[str] = Query(default=None),
    strike_range: int = Query(default=15, ge=5, le=40),
):
    return await nse_service.get_option_chain(symbol=symbol, expiry=expiry, strike_range=strike_range)
