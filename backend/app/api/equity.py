from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.services.db import add_watchlist_symbol, list_watchlist, remove_watchlist_symbol
from app.services.nse_service import nse_service

router = APIRouter(prefix="/api/equity", tags=["equity"])


class WatchlistItem(BaseModel):
    symbol: str


@router.get("/search")
async def search_symbols(q: str = Query(default="")):
    return await nse_service.search_symbols(q)


@router.get("/quote/{symbol}")
async def get_quote(symbol: str):
    return await nse_service.get_equity_quote(symbol)


@router.get("/history/{symbol}")
async def get_history(symbol: str, timeframe: str = Query(default="1D")):
    return await nse_service.get_equity_history(symbol, timeframe=timeframe)


@router.get("/watchlist")
async def get_watchlist():
    symbols = list_watchlist()
    quotes = []
    for sym in symbols:
        q = await nse_service.get_equity_quote(sym)
        quotes.append({
            "symbol": q["symbol"],
            "name": q["name"],
            "ltp": q["ltp"],
            "change": q["change"],
            "pct_change": q["pct_change"],
            "source": q["source"],
        })
    return quotes


@router.post("/watchlist")
async def add_watchlist(body: WatchlistItem):
    return {"symbols": add_watchlist_symbol(body.symbol)}


@router.delete("/watchlist/{symbol}")
async def delete_watchlist(symbol: str):
    return {"symbols": remove_watchlist_symbol(symbol)}
