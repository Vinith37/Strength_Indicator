#!/usr/bin/env python3
"""
Auto-generates architecture.html by scanning the actual NSE Pulse repo:
- Next.js routes & UI components
- FastAPI API routers & endpoints
- Backend services & SQLite tables
- External data sources & git metadata

Run manually: python3 scripts/update_architecture.py
Automatically runs on every git commit via .githooks/pre-commit.
"""

from __future__ import annotations

import ast
import html
import re
import sqlite3
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_API = ROOT / "backend" / "app" / "api"
BACKEND_SVC = ROOT / "backend" / "app" / "services"
BACKEND_CORE = ROOT / "backend" / "app" / "core"
FRONTEND_APP = ROOT / "frontend" / "src" / "app"
FRONTEND_COMP = ROOT / "frontend" / "src" / "components"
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


def scan_frontend_components() -> list[str]:
    comps = []
    if FRONTEND_COMP.exists():
        for p in sorted(FRONTEND_COMP.rglob("*.tsx")) + sorted(FRONTEND_COMP.rglob("*.ts")):
            comps.append(p.relative_to(FRONTEND_COMP).as_posix())
    return comps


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
                        m = re.match(r"router\.(get|post|put|delete|patch)\(['\"]([^'\"]*)['\"]", dec_src)
                        if m:
                            method = m.group(1).upper()
                            sub = m.group(2)
                            endpoints.append((py.stem, method, f"{prefix}{sub}"))
        except SyntaxError:
            continue
    return endpoints


def scan_services(directory: Path) -> list[str]:
    if not directory.exists():
        return []
    return [p.name for p in sorted(directory.glob("*.py")) if p.name != "__init__.py"]


def scan_db_tables() -> list[tuple[str, str]]:
    tables: list[tuple[str, str]] = []
    if DB_PATH.exists():
        try:
            with sqlite3.connect(str(DB_PATH)) as conn:
                for (tbl,) in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                ).fetchall():
                    try:
                        cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
                        tables.append((tbl, f"{cnt} rows"))
                    except Exception:
                        tables.append((tbl, "table"))
        except Exception:
            pass
    if not tables:
        tables = [
            ("signal_history", "schema"),
            ("screener_latest", "schema"),
            ("saved_strategies", "schema"),
            ("watchlist", "schema"),
            ("custom_indicators", "schema"),
        ]
    return tables


def pill_list(items: list[str], cls: str = "") -> str:
    return "".join(f'<span class="pill {cls}">{html.escape(i)}</span>' for i in items)


def generate_html() -> str:
    branch, commit = git_info()
    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    routes = scan_frontend_routes()
    components = scan_frontend_components()
    endpoints = scan_api_endpoints()
    services = scan_services(BACKEND_SVC)
    core_mods = scan_services(BACKEND_CORE)
    tables = scan_db_tables()

    ep_rows = "".join(
        f'<tr><td><span class="m m-{m.lower()}">{m}</span></td>'
        f'<td><code>{html.escape(path)}</code></td>'
        f'<td class="muted">{html.escape(mod)}.py</td></tr>'
        for mod, m, path in endpoints
    )
    tbl_items = "".join(
        f'<div class="kv"><code>{html.escape(t)}</code><span class="muted">{html.escape(info)}</span></div>'
        for t, info in tables
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>NSE Pulse — System Architecture</title>
<style>
  :root {{
    --bg: #0b0e14; --panel: #111622; --panel-alt: #0f1420;
    --border: #222b3e; --text: #e6edf7; --muted: #8b98b2;
    --blue: #3b82f6; --green: #10b981; --amber: #f59e0b; --purple: #a855f7;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.5; padding: 24px;
  }}
  .wrap {{ max-width: 1180px; margin: 0 auto; }}
  header {{
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 12px; padding: 16px 20px; border: 1px solid var(--border);
    border-radius: 14px; background: var(--panel); margin-bottom: 20px;
  }}
  header h1 {{ margin: 0; font-size: 18px; letter-spacing: -0.01em; }}
  header h1 span {{ color: var(--blue); }}
  .meta {{ font-size: 12px; color: var(--muted); display: flex; gap: 10px; flex-wrap: wrap; }}
  .badge {{
    border: 1px solid var(--border); background: var(--panel-alt);
    padding: 3px 9px; border-radius: 999px; font-size: 11px; color: #cbd5e1;
  }}
  .flow {{
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px;
    margin-bottom: 20px;
  }}
  @media (max-width: 900px) {{ .flow {{ grid-template-columns: 1fr 1fr; }} }}
  @media (max-width: 560px) {{ .flow {{ grid-template-columns: 1fr; }} }}
  .node {{
    border: 1px solid var(--border); border-radius: 12px; background: var(--panel);
    padding: 14px 16px; position: relative;
  }}
  .node-tag {{
    font-size: 10px; font-weight: 700; text-transform: uppercase;
    letter-spacing: 0.06em; margin-bottom: 6px;
  }}
  .tag-blue {{ color: #60a5fa; }}
  .tag-green {{ color: #34d399; }}
  .tag-amber {{ color: #fbbf24; }}
  .tag-purple {{ color: #c084fc; }}
  .node h2 {{ margin: 0 0 8px 0; font-size: 14px; }}
  .node p {{ margin: 0 0 10px 0; font-size: 12px; color: var(--muted); }}
  .pills {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .pill {{
    font-size: 11px; padding: 2px 8px; border-radius: 6px;
    background: var(--panel-alt); border: 1px solid var(--border); color: #dbeafe;
  }}
  .pill-g {{ color: #a7f3d0; border-color: rgba(16,185,129,0.3); }}
  .pill-a {{ color: #fde68a; border-color: rgba(245,158,11,0.3); }}
  .pill-p {{ color: #e9d5ff; border-color: rgba(168,85,247,0.3); }}
  .grid2 {{ display: grid; grid-template-columns: 1.45fr 1fr; gap: 14px; }}
  @media (max-width: 860px) {{ .grid2 {{ grid-template-columns: 1fr; }} }}
  .card {{
    border: 1px solid var(--border); border-radius: 12px; background: var(--panel);
    padding: 16px; overflow-x: auto;
  }}
  .card h3 {{ margin: 0 0 12px 0; font-size: 13px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th, td {{ padding: 6px 8px; border-bottom: 1px solid #1a2234; text-align: left; }}
  th {{ font-size: 10px; text-transform: uppercase; color: var(--muted); }}
  .muted {{ color: var(--muted); }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; color: #e2e8f0; }}
  .m {{
    display: inline-block; min-width: 52px; text-align: center; font-size: 10px; font-weight: 700;
    padding: 1px 6px; border-radius: 4px;
  }}
  .m-get {{ background: rgba(16,185,129,0.16); color: #6ee7b7; }}
  .m-post {{ background: rgba(59,130,246,0.18); color: #93c5fd; }}
  .m-put {{ background: rgba(245,158,11,0.16); color: #fcd34d; }}
  .m-delete {{ background: rgba(239,68,68,0.16); color: #fca5a5; }}
  .kv {{
    display: flex; justify-content: space-between; align-items: center;
    padding: 7px 0; border-bottom: 1px solid #1a2234; font-size: 12px;
  }}
  footer {{
    margin-top: 18px; text-align: center; font-size: 11px; color: #64748b;
  }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>NSE <span>Pulse</span> — System Architecture</h1>
      <div class="meta">Auto-generated from live repository structure on every commit</div>
    </div>
    <div class="meta">
      <span class="badge">Branch: <strong>{html.escape(branch)}</strong></span>
      <span class="badge">Commit: <strong>{html.escape(commit)}</strong></span>
      <span class="badge">Updated: <strong>{html.escape(now_ist)}</strong></span>
    </div>
  </header>

  <section class="flow">
    <div class="node">
      <div class="node-tag tag-blue">1 · Frontend (Port 3000)</div>
      <h2>Next.js App Router</h2>
      <p>Dark financial UI with Strength Screener, F&amp;O Chain &amp; Strategy Builder, and Math &amp; Algo reference.</p>
      <div class="pills">{pill_list(routes)}</div>
      <p style="margin-top:10px;margin-bottom:4px;font-size:11px;">Components:</p>
      <div class="pills">{pill_list(components)}</div>
    </div>

    <div class="node">
      <div class="node-tag tag-green">2 · Backend Bridge (Port 8001)</div>
      <h2>FastAPI + Services</h2>
      <p>Async TTL caching, 0.35s NSE-safe rate limiter, Black-Scholes payoff engine, and openpyxl .xlsx export.</p>
      <div class="pills">{pill_list(services, "pill-g")}</div>
      <p style="margin-top:10px;margin-bottom:4px;font-size:11px;">Core:</p>
      <div class="pills">{pill_list(core_mods, "pill-g")}</div>
    </div>

    <div class="node">
      <div class="node-tag tag-amber">3 · Data Sources</div>
      <h2>Live Market Feeds</h2>
      <p>Parallel live feeds with automatic fallback &amp; expiry rollover (DTE &le; 4).</p>
      <div class="pills">
        <span class="pill pill-a">NseKit / NSE India</span>
        <span class="pill pill-a">Yahoo Finance (18mo)</span>
        <span class="pill pill-a">Research360 Option Chain</span>
        <span class="pill pill-a">Mock Fallback</span>
      </div>
    </div>

    <div class="node">
      <div class="node-tag tag-purple">4 · Persistence</div>
      <h2>Local SQLite DB</h2>
      <p>Single-file store at <code>backend/data/platform.db</code> (60-day EOD Signal History retention).</p>
      <div class="pills">{pill_list([t for t, _ in tables], "pill-p")}</div>
    </div>
  </section>

  <section class="grid2">
    <div class="card">
      <h3>FastAPI Endpoints ({len(endpoints)} routes)</h3>
      <table>
        <thead><tr><th>Method</th><th>Path</th><th>Router</th></tr></thead>
        <tbody>{ep_rows}</tbody>
      </table>
    </div>

    <div class="card">
      <h3>SQLite Tables (platform.db)</h3>
      {tbl_items}
      <h3 style="margin-top:18px;">Auto-Update Flow</h3>
      <p style="font-size:12px;color:#94a3b8;margin:0;">
        Whenever you commit changes, <code>.githooks/pre-commit</code> executes
        <code>scripts/update_architecture.py</code>, regenerates <code>architecture.html</code>,
        and stages it automatically in the same commit.
      </p>
      <p style="font-size:11px;color:#64748b;margin:8px 0 0 0;">
        Enable on a fresh clone: <code>git config core.hooksPath .githooks</code>
      </p>
    </div>
  </section>

  <footer>NSE Pulse · Generated by <code>scripts/update_architecture.py</code></footer>
</div>
</body>
</html>
"""


def main() -> None:
    OUT_FILE.write_text(generate_html(), encoding="utf-8")
    print(f"Updated {OUT_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
