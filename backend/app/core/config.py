import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = Path(os.getenv("DB_PATH", str(DATA_DIR / "platform.db")))

# TTL Cache durations (seconds)
TTL_MARKET_STATUS = int(os.getenv("TTL_MARKET_STATUS", "10"))
TTL_LIVE_QUOTE = int(os.getenv("TTL_LIVE_QUOTE", "10"))
TTL_OPTION_CHAIN = int(os.getenv("TTL_OPTION_CHAIN", "12"))
TTL_HISTORY = int(os.getenv("TTL_HISTORY", "600"))       # 10 min
TTL_REFERENCE = int(os.getenv("TTL_REFERENCE", "1800"))  # 30 min

# NSE-safe rate limiting
RATE_LIMIT_SECONDS = float(os.getenv("RATE_LIMIT_SECONDS", "0.35"))

# Fallback behavior
FORCE_MOCK = os.getenv("FORCE_MOCK", "false").lower() in ("1", "true", "yes")
LIVE_REQUEST_TIMEOUT = float(os.getenv("LIVE_REQUEST_TIMEOUT", "12.0"))

# CORS
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,https://optionsstrategies.in,https://www.optionsstrategies.in",
    ).split(",")
    if o.strip()
]

# Risk-free rate for Black-Scholes (India 91-day T-Bill approx)
DEFAULT_RISK_FREE_RATE = float(os.getenv("RISK_FREE_RATE", "0.068"))
