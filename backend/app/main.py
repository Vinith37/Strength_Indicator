from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import equity, fno, indicators, market, rrg, screener, strategies
from app.core.config import CORS_ORIGINS, FORCE_MOCK
from app.services.db import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="NSE Equity & F&O Analytics API",
    version="0.1.0",
    description="FastAPI bridge over NseKit-MCP with TTL caching, rate limiting, and Black-Scholes analytics.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(market.router)
app.include_router(equity.router)
app.include_router(fno.router)
app.include_router(indicators.router)
app.include_router(strategies.router)
app.include_router(screener.router)
app.include_router(rrg.router)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "force_mock": FORCE_MOCK,
    }
