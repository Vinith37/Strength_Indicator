#!/usr/bin/env python3
"""
Auto-generates architecture.html as an interactive Mermaid flowchart
by scanning the live NSE Pulse repository:
- Next.js routes & UI components
- FastAPI routers & endpoints
- Backend services & core modules
- External data sources & SQLite tables

Run manually: python3 scripts/update_architecture.py
Automatically runs on every git commit via .githooks/pre-commit.
"""

from __future__ import annotations

import ast
import html
import re
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_API = ROOT / "backend" / "app" / "api"
BACKEND_SVC = ROOT / "backend" / "app" / "services"
BACKEND_CORE = ROOT / "backend" / "app" / "core"
FRONTEND_APP = ROOT / "frontend" / "src" / "app"
DB_PATH = ROOT / "backend" / "data" / "platform.db"
OUT_FILE = ROOT / "architecture.html"

IST = timezone(timedelta(hours=5, minutes=30))


def git_info() -> tuple[str, str]:
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True
        ).strip()
        branch = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ROOT, text=True
        ).strip()
        return branch, commit
    except Exception:
        return "main", "local"


def scan_frontend_routes() -> list[str]:
    routes = []
    if FRONTEND_APP.exists():
        for p in sorted(FRONTEND_APP.rglob("page.tsx")):
            rel = p.parent.relative_to(FRONTEND_APP)
            route = "/" if str(rel) == "." else f"/{rel.as_posix()}"
            routes.append(route)
    return routes


def scan_api_endpoints() -> list[tuple[str, str, str]]:
    endpoints: list[tuple[str, str, str]] = []
    if not BACKEND_API.exists():
        return endpoints
    for py in sorted(BACKEND_API.glob("*.py")):
        if py.name == "__init__.py":
            continue
        text = py.read_text(encoding="utf-8", errors="ignore")
        prefix_m = re.search(r'APIRouter\([^)]*prefix\s*=\s*["\']([^"\']+)["\']', text)
        prefix = prefix_m.group(1) if prefix_m else ""
        try:
            tree = ast.parse(text)
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for dec in node.decorator_list:
                        dec_src = ast.unparse(dec)
                        m = re.match(
                            r"router\.(get|post|put|delete|patch)\(['\"]([^'\"]*)['\"]",
                            dec_src,
                        )
                        if m:
                            endpoints.append((py.stem, m.group(1).upper(), f"{prefix}{m.group(2)}"))
        except SyntaxError:
            continue
    return endpoints


def scan_py_modules(directory: Path) -> list[str]:
    if not directory.exists():
        return []
    return [p.stem for p in sorted(directory.glob("*.py")) if p.name != "__init__.py"]


def scan_db_tables() -> list[tuple[str, int | None]]:
    tables: list[tuple[str, int | None]] = []
    if DB_PATH.exists():
        try:
            with sqlite3.connect(str(DB_PATH)) as conn:
                for (tbl,) in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                ).fetchall():
                    try:
                        cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
                        tables.append((tbl, cnt))
                    except Exception:
                        tables.append((tbl, None))
        except Exception:
            pass
    if not tables:
        tables = [
            ("signal_history", None),
            ("screener_latest", None),
            ("saved_strategies", None),
            ("watchlist", None),
            ("custom_indicators", None),
        ]
    return tables


def build_mermaid(
    routes: list[str],
    endpoints: list[tuple[str, str, str]],
    services: list[str],
    core_mods: list[str],
    tables: list[tuple[str, int | None]],
) -> str:
    routers = sorted({mod for mod, _, _ in endpoints})
    lines = [
        "flowchart LR",
        '  User(["👤 User Browser"])',
        "",
        '  subgraph FE["Next.js Frontend :3000"]',
    ]
    for i, r in enumerate(routes):
        label = r if r != "/" else "/ (redirect)"
        lines.append(f'    FE_{i}["{label}"]')
    lines.append("  end")
    lines.append("")

    lines.append('  subgraph API["FastAPI Backend :8001"]')
    for r in routers:
        cnt = sum(1 for mod, _, _ in endpoints if mod == r)
        lines.append(f'    R_{r}["/api/{r} ({cnt} routes)"]')
    lines.append("  end")
    lines.append("")

    lines.append('  subgraph SVC["Backend Services & Core"]')
    for s in services:
        lines.append(f'    S_{s}["{s}.py"]')
    for c in core_mods:
        lines.append(f'    C_{c}["core/{c}.py"]')
    lines.append("  end")
    lines.append("")

    lines.append('  subgraph EXT["External Live Data Feeds"]')
    lines.append('    NSE["NseKit / NSE India"]')
    lines.append('    YF["Yahoo Finance (18mo)"]')
    lines.append('    R360["Research360 Option Chain"]')
    lines.append('    MOCK["Mock Fallback"]')
    lines.append("  end")
    lines.append("")

    lines.append('  subgraph DB["SQLite (backend/data/platform.db)"]')
    for t, cnt in tables:
        info = f" ({cnt} rows)" if cnt is not None else ""
        lines.append(f'    T_{t}[("{t}{info}")]')
    lines.append("  end")
    lines.append("")

    # Specific Page -> Router Connections
    lines.append("  User --> FE")
    route_ids = {r: f"FE_{i}" for i, r in enumerate(routes)}
    if "/equity" in route_ids and "screener" in routers:
        lines.append(f'  {route_ids["/equity"]} --> R_screener')
    if "/fno" in route_ids:
        if "fno" in routers:
            lines.append(f'  {route_ids["/fno"]} --> R_fno')
        if "strategies" in routers:
            lines.append(f'  {route_ids["/fno"]} --> R_strategies')
    if "/sectors" in route_ids and "rrg" in routers:
        lines.append(f'  {route_ids["/sectors"]} --> R_rrg')
    if "market" in routers:
        lines.append("  FE --> R_market")
    if "equity" in routers and "/equity" in route_ids:
        lines.append(f'  {route_ids["/equity"]} -.-> R_equity')
    if "indicators" in routers and "/equity" in route_ids:
        lines.append(f'  {route_ids["/equity"]} -.-> R_indicators')

    # Router -> Service Connections
    if "screener" in routers and "strength_screener" in services:
        lines.append("  R_screener --> S_strength_screener")
    if "rrg" in routers and "rrg" in services:
        lines.append("  R_rrg --> S_rrg")
    if "fno" in routers and "nse_service" in services:
        lines.append("  R_fno --> S_nse_service")
    if "market" in routers and "nse_service" in services:
        lines.append("  R_market --> S_nse_service")
    if "equity" in routers and "nse_service" in services:
        lines.append("  R_equity --> S_nse_service")
    if "strategies" in routers and "black_scholes" in services:
        lines.append("  R_strategies --> S_black_scholes")
    if "strategies" in routers and "db" in services:
        lines.append("  R_strategies --> S_db")
    if "indicators" in routers and "db" in services:
        lines.append("  R_indicators --> S_db")

    # Service -> Core / External / DB Connections
    if "rrg" in services and "nse_service" in services:
        lines.append("  S_rrg --> S_nse_service")
    if "rrg" in services and "cache" in core_mods:
        lines.append("  S_rrg --> C_cache")
    if "nse_service" in services:
        if "cache" in core_mods:
            lines.append("  S_nse_service --> C_cache")
        if "rate_limiter" in core_mods:
            lines.append("  S_nse_service --> C_rate_limiter")
        lines.append("  S_nse_service --> NSE")
        lines.append("  S_nse_service --> MOCK")
    if "strength_screener" in services:
        lines.append("  S_strength_screener --> YF")
        lines.append("  S_strength_screener --> R360")
        for t, _ in tables:
            if t in ("signal_history", "screener_latest"):
                lines.append(f"  S_strength_screener --> T_{t}")
    if "db" in services:
        for t, _ in tables:
            if t in ("saved_strategies", "watchlist", "custom_indicators"):
                lines.append(f"  S_db --> T_{t}")

    return "\n".join(lines)


def generate_html() -> str:
    branch, commit = git_info()
    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    routes = scan_frontend_routes()
    endpoints = scan_api_endpoints()
    services = scan_py_modules(BACKEND_SVC)
    core_mods = scan_py_modules(BACKEND_CORE)
    tables = scan_db_tables()
    mermaid_src = build_mermaid(routes, endpoints, services, core_mods, tables)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NSE Pulse — System Architecture Flowchart</title>
<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<style>
  :root {{
    --bg: #0b0e14; --panel: #111622; --border: #222b3e;
    --text: #e6edf7; --muted: #8b98b2; --blue: #3b82f6;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 20px; background: var(--bg); color: var(--text);
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  }}
  .wrap {{ max-width: 1400px; margin: 0 auto; }}
  header {{
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 10px; padding: 14px 18px; border: 1px solid var(--border);
    border-radius: 12px; background: var(--panel); margin-bottom: 16px;
  }}
  header h1 {{ margin: 0; font-size: 17px; }}
  header h1 span {{ color: var(--blue); }}
  .meta {{ display: flex; flex-wrap: wrap; gap: 8px; font-size: 11px; color: var(--muted); }}
  .badge {{
    padding: 3px 9px; border-radius: 999px; border: 1px solid var(--border);
    background: #0f1420; color: #cbd5e1;
  }}
  .canvas {{
    border: 1px solid var(--border); border-radius: 14px; background: var(--panel);
    padding: 20px; overflow-x: auto;
  }}
  .mermaid {{ display: flex; justify-content: center; min-width: 900px; }}
  footer {{
    margin-top: 12px; text-align: center; font-size: 11px; color: #64748b;
  }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; color: #cbd5e1; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>NSE <span>Pulse</span> — System Architecture Flowchart</h1>
      <div class="meta">Auto-updated on every commit via <code>.githooks/pre-commit</code></div>
    </div>
    <div class="meta">
      <span class="badge">Branch: <strong>{html.escape(branch)}</strong></span>
      <span class="badge">Commit: <strong>{html.escape(commit)}</strong></span>
      <span class="badge">Updated: <strong>{html.escape(now_ist)}</strong></span>
      <span class="badge">Routes: <strong>{len(routes)} UI</strong> · <strong>{len(endpoints)} API</strong></span>
    </div>
  </header>

  <div class="canvas">
    <pre class="mermaid">
{mermaid_src}
    </pre>
  </div>

  <footer>
    Auto-generated by <code>scripts/update_architecture.py</code> · Fresh clone: <code>git config core.hooksPath .githooks</code>
  </footer>
</div>
<script>
  mermaid.initialize({{
    startOnLoad: true,
    theme: "dark",
    flowchart: {{ curve: "basis", nodeSpacing: 34, rankSpacing: 52 }},
    themeVariables: {{
      darkMode: true,
      background: "#111622",
      primaryColor: "#162036",
      primaryBorderColor: "#3b82f6",
      primaryTextColor: "#e6edf7",
      lineColor: "#64748b",
      secondaryColor: "#14261f",
      tertiaryColor: "#1e1a2e"
    }}
  }});
</script>
</body>
</html>
"""


def main() -> None:
    OUT_FILE.write_text(generate_html(), encoding="utf-8")
    print(f"Updated {OUT_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
