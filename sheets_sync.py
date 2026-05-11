"""
sheets_sync.py
──────────────
Đồng bộ dữ liệu từ SQLite lên Google Sheets.
- Mỗi sector = 1 tab, tab 'all' = tổng hợp
- Sync incremental theo URL — không xóa full sheet mỗi lần
- Chỉ sync bài có relevance_score >= threshold (mặc định 40)
Cột chuẩn: Ngày | Nguồn | Tỉnh | Tên dự án | Loại | Giá trị | Score | URL | Tóm tắt | FM Tags
"""
import logging
from datetime import datetime
from typing import Any

import db
from config import (
    GSHEET_CREDENTIALS_FILE, GSHEET_SPREADSHEET_ID,
    GSHEET_SYNC_THRESHOLD, SECTOR_META,
)

log = logging.getLogger(__name__)

# ── Cột chuẩn theo spec ────────────────────────────────────────────────────────
HEADERS = [
    "Ngày đăng", "Nguồn", "Tỉnh/TP", "Tiêu đề / Tên dự án",
    "Loại dự án", "Giá trị (VND)", "Score",
    "PPP", "FM Tags", "Tóm tắt", "URL",
]


def _check_credentials() -> bool:
    if not GSHEET_CREDENTIALS_FILE.exists():
        log.warning(f"Không tìm thấy {GSHEET_CREDENTIALS_FILE} — bỏ qua Sheets sync")
        return False
    if GSHEET_SPREADSHEET_ID == "YOUR_SPREADSHEET_ID_HERE":
        log.warning("GSHEET_SPREADSHEET_ID chưa cấu hình — bỏ qua Sheets sync")
        return False
    return True


def _get_client():
    import gspread
    from google.oauth2.service_account import Credentials
    creds = Credentials.from_service_account_file(
        str(GSHEET_CREDENTIALS_FILE),
        scopes=[
            "https://spreadsheets.google.com/feeds",
            "https://www.googleapis.com/auth/drive",
        ],
    )
    return gspread.authorize(creds)


def _ensure_tab(spreadsheet, tab_name: str):
    try:
        return spreadsheet.worksheet(tab_name)
    except Exception:
        ws = spreadsheet.add_worksheet(title=tab_name, rows=2000, cols=len(HEADERS) + 2)
        return ws


def _fmt(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:,.0f}"
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    return str(v)


def _article_to_row(a: dict) -> list[str]:
    return [
        _fmt(a.get("published_at", "")[:10]),
        _fmt(a.get("source_name")),
        _fmt(a.get("location_province")),
        _fmt(a.get("raw_title") or a.get("title")),
        _fmt(a.get("project_type")),
        _fmt(a.get("estimated_value_vnd")),
        _fmt(a.get("relevance_score")),
        "Có" if a.get("is_ppp") else "Không",
        _fmt(a.get("fm_opportunity_tags")),
        _fmt(a.get("summary_vi")),
        _fmt(a.get("url")),
    ]


def _apply_header_format(ws, n_cols: int):
    try:
        import gspread.utils as gu
        end_col = gu.rowcol_to_a1(1, n_cols)
        ws.format(f"A1:{end_col}", {
            "backgroundColor": {"red": 0.044, "green": 0.118, "blue": 0.247},
            "textFormat": {
                "foregroundColor": {"red": 1, "green": 1, "blue": 1},
                "bold": True,
                "fontSize": 10,
            },
            "horizontalAlignment": "CENTER",
        })
    except Exception:
        pass


def _sync_tab(ws, articles: list[dict]):
    """
    Sync incremental:
    - Đọc URL hiện có trên sheet (cột URL = cột cuối)
    - Chỉ append bài chưa có; không xóa bài cũ
    """
    try:
        all_rows = ws.get_all_values()
    except Exception:
        all_rows = []

    if not all_rows:
        # Sheet còn trống → write header + data
        rows = [HEADERS] + [_article_to_row(a) for a in articles]
        ws.update("A1", rows, value_input_option="USER_ENTERED")
        _apply_header_format(ws, len(HEADERS))
        return len(articles)

    # Lấy tập URL đã có trên sheet (cột URL = cột cuối = index -1)
    try:
        url_col = HEADERS.index("URL")
        existing_urls = {row[url_col] for row in all_rows[1:] if len(row) > url_col}
    except Exception:
        existing_urls = set()

    # Lọc bài chưa có
    new_articles = [a for a in articles if a.get("url") not in existing_urls]
    if not new_articles:
        return 0

    new_rows = [_article_to_row(a) for a in new_articles]
    next_row = len(all_rows) + 1
    ws.update(f"A{next_row}", new_rows, value_input_option="USER_ENTERED")
    return len(new_rows)


def sync_all(min_score: int = None):
    """
    Sync toàn bộ dữ liệu lên Google Sheets.
    Mỗi sector = 1 tab; tab 'all' = tổng hợp tất cả sector.
    """
    if not _check_credentials():
        return

    try:
        client      = _get_client()
        spreadsheet = client.open_by_key(GSHEET_SPREADSHEET_ID)
        log.info(f"Kết nối Google Sheets: '{spreadsheet.title}'")
    except Exception as e:
        log.error(f"Không thể mở Spreadsheet: {e}")
        return

    threshold = min_score if min_score is not None else GSHEET_SYNC_THRESHOLD
    all_articles = db.get_classified_for_sync(min_score=threshold)

    # Sync từng sector
    from config import ACTIVE_SECTORS
    for sector_id in ACTIVE_SECTORS:
        meta     = SECTOR_META.get(sector_id, {})
        tab_name = meta.get("sheet_tab", sector_id)
        arts     = [a for a in all_articles if a.get("sector") == sector_id]
        try:
            ws  = _ensure_tab(spreadsheet, tab_name)
            cnt = _sync_tab(ws, arts)
            log.info(f"Tab '{tab_name}': +{cnt} bài mới ({len(arts)} tổng)")
        except Exception as e:
            log.error(f"Sync tab '{tab_name}' thất bại: {e}")

    # Tab 'all' — tổng hợp
    try:
        ws  = _ensure_tab(spreadsheet, "all")
        cnt = _sync_tab(ws, all_articles)
        log.info(f"Tab 'all': +{cnt} bài mới ({len(all_articles)} tổng)")
    except Exception as e:
        log.error(f"Sync tab 'all' thất bại: {e}")

    log.info("Google Sheets sync hoàn tất ✅")


if __name__ == "__main__":
    db.init_db()
    sync_all()
