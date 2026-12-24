from typing import Any, Literal, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.db import delete_indicator, list_indicators, upsert_indicator

router = APIRouter(prefix="/api/indicators", tags=["indicators"])


class IndicatorPayload(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=80)
    pane_type: Literal["overlay", "oscillator"] = "overlay"
    color: str = "#2962ff"
    code: str = Field(..., min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    visible: bool = True


@router.get("")
async def get_all_indicators():
    return list_indicators()


@router.post("")
async def create_indicator(body: IndicatorPayload):
    return upsert_indicator(body.model_dump())


@router.put("/{indicator_id}")
async def update_indicator(indicator_id: str, body: IndicatorPayload):
    return upsert_indicator(body.model_dump(), indicator_id=indicator_id)


@router.delete("/{indicator_id}")
async def remove_indicator(indicator_id: str):
    deleted = delete_indicator(indicator_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Indicator not found")
    return {"deleted": True, "id": indicator_id}
