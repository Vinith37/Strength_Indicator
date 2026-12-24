from typing import Literal, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.black_scholes import LOT_SIZES_DEFAULT, analyze_strategy_payoff
from app.services.db import delete_strategy, list_strategies, upsert_strategy

router = APIRouter(prefix="/api", tags=["strategies"])


class StrategyLeg(BaseModel):
    id: str
    action: Literal["BUY", "SELL"]
    option_type: Literal["CE", "PE", "FUT"]
    strike: float
    expiry: Optional[str] = None
    lots: int = Field(default=1, ge=1)
    lot_size: Optional[int] = None
    entry_price: float = Field(..., ge=0)
    exit_price: Optional[float] = Field(default=None, ge=0)
    iv: float = 14.0
    active: bool = True
    closed: bool = False


class PayoffRequest(BaseModel):
    symbol: str = "NIFTY"
    spot: float
    legs: list[StrategyLeg]
    days_to_expiry: float = 7.0
    target_dte: Optional[float] = None
    iv_shift_pct: float = 0.0
    target_spot: Optional[float] = None
    lot_size: Optional[int] = None


class StrategySavePayload(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=100)
    symbol: str
    expiry: Optional[str] = None
    legs: list[StrategyLeg]


@router.post("/payoff")
async def calculate_payoff(body: PayoffRequest):
    lot_size = body.lot_size or LOT_SIZES_DEFAULT.get(body.symbol.upper(), 75)
    return analyze_strategy_payoff(
        spot=body.spot,
        legs=[l.model_dump() for l in body.legs],
        days_to_expiry=body.days_to_expiry,
        target_dte=body.target_dte,
        iv_shift_pct=body.iv_shift_pct,
        target_spot=body.target_spot,
        lot_size=lot_size,
    )


@router.get("/strategies")
async def get_strategies():
    return list_strategies()


@router.post("/strategies")
async def save_strategy(body: StrategySavePayload):
    return upsert_strategy(body.model_dump())


@router.delete("/strategies/{strategy_id}")
async def remove_strategy(strategy_id: str):
    if not delete_strategy(strategy_id):
        raise HTTPException(status_code=404, detail="Strategy not found")
    return {"deleted": True, "id": strategy_id}
