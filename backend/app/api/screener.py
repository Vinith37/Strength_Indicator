from io import BytesIO
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from app.services.strength_screener import (
    ALL_SCREENER_HEADERS,
    get_latest_screener,
    get_signal_history,
    reset_signal_history,
    run_screener_scan,
)

router = APIRouter(prefix="/api/screener", tags=["screener"])


def _write_sheet(ws, rows: list[dict], preferred_headers: Optional[list[str]] = None) -> None:
    if not rows:
        headers = preferred_headers or ["No Data"]
        ws.append(headers)
        ws.freeze_panes = "A2"
        return

    headers = preferred_headers or list(rows[0].keys())
    ws.append(headers)
    header_fill = PatternFill(start_color="0F1420", end_color="0F1420", fill_type="solid")
    header_font = Font(bold=True, color="E6EDF7")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font

    for r in rows:
        ws.append([r.get(h, "") for h in headers])

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 10), 32)


@router.get("/latest")
async def latest_screener():
    return get_latest_screener()


@router.post("/run")
async def trigger_screener_run():
    try:
        return await run_screener_scan()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Screener scan failed: {exc}")


@router.get("/history")
async def signal_history(
    ticker: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=2000),
):
    return get_signal_history(ticker=ticker, limit=limit)


@router.delete("/history")
async def clear_signal_history():
    return reset_signal_history()


@router.get("/export.xlsx")
async def export_screener_xlsx():
    latest = get_latest_screener()
    history = get_signal_history(limit=5000)

    wb = Workbook()
    ws_main = wb.active
    ws_main.title = "Strength_Indicators"
    _write_sheet(ws_main, latest.get("rows", []), preferred_headers=ALL_SCREENER_HEADERS)

    ws_hist = wb.create_sheet("Signal_History")
    _write_sheet(ws_hist, history, preferred_headers=ALL_SCREENER_HEADERS)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    snap_date = latest.get("snapshot_date") or "latest"
    filename = f"strength_screener_{snap_date}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/history/export.xlsx")
async def export_ticker_history_xlsx(ticker: str = Query(...)):
    rows = get_signal_history(ticker=ticker, limit=2000)
    wb = Workbook()
    ws = wb.active
    clean_name = ticker.replace(".NS", "").strip()[:28] or "History"
    ws.title = clean_name
    _write_sheet(ws, rows, preferred_headers=ALL_SCREENER_HEADERS)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"{clean_name}_signal_history.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
