"""
config.py — PMC PPP Intelligence Platform v1.0
Cấu hình toàn hệ thống. Không commit file này nếu chứa key thật.
Tất cả secret đặt trong biến môi trường hoặc file .env.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ── Đường dẫn ─────────────────────────────────────────────────────────────────
BASE_DIR  = Path(__file__).parent
DB_PATH   = BASE_DIR / "data" / "ppp_intel.db"
LOG_DIR   = BASE_DIR / "logs"
DATA_DIR  = BASE_DIR / "data"
DEBUG_DIR = BASE_DIR / "debug"

for _d in [DB_PATH.parent, LOG_DIR, DATA_DIR, DEBUG_DIR]:
    _d.mkdir(parents=True, exist_ok=True)

# ── API Keys ───────────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "YOUR_GEMINI_API_KEY_HERE")

# ── Google Sheets ──────────────────────────────────────────────────────────────
GSHEET_CREDENTIALS_FILE = BASE_DIR / "gservice_account.json"
GSHEET_SPREADSHEET_ID   = os.getenv("GSHEET_SPREADSHEET_ID", "YOUR_SPREADSHEET_ID_HERE")
GSHEET_SYNC_THRESHOLD   = 40   # chỉ sync bài có relevance_score >= ngưỡng này

# ── Gemini ─────────────────────────────────────────────────────────────────────
GEMINI_MODEL       = "gemini-2.0-flash"
GEMINI_TEMPERATURE = 0.1
GEMINI_MAX_TOKENS  = 1024
USD_TO_VND         = 25_000   # tỷ giá ước tính để hiển thị cost

# Giá Gemini 2.0 Flash (USD / 1M tokens) — cập nhật theo bảng giá thực tế
GEMINI_PRICE_INPUT_PER_1M  = 0.075
GEMINI_PRICE_OUTPUT_PER_1M = 0.30

# ── Scraper ────────────────────────────────────────────────────────────────────
REQUEST_TIMEOUT    = 15      # giây
REQUEST_DELAY_MIN  = 1.0     # giây delay tối thiểu giữa các request
REQUEST_DELAY_MAX  = 3.0     # giây delay tối đa
MAX_PAGES          = 5       # số trang tối đa mỗi nguồn mỗi lần chạy
LOOKBACK_DAYS      = 1       # lấy tin trong 24h gần nhất (lần đầu = 30 ngày)
FIRST_RUN_DAYS     = 30      # lần đầu chạy: lấy 30 ngày

# ── Classifier ─────────────────────────────────────────────────────────────────
RELEVANCE_THRESHOLD_HOT    = 80   # score >= 80: HOT (badge vàng GOLD)
RELEVANCE_THRESHOLD_HIGH   = 60   # score 60-79: Liên quan cao
RELEVANCE_THRESHOLD_MEDIUM = 40   # score 40-59: Có thể liên quan
RELEVANCE_THRESHOLD_LOW    = 20   # score 20-39: Liên quan thấp

# ── Scheduler ─────────────────────────────────────────────────────────────────
SCHEDULE_TIME     = "06:00"
SCHEDULE_TIMEZONE = "Asia/Ho_Chi_Minh"

# ── MVP: Sector & Sources ──────────────────────────────────────────────────────
# Phase 2 sẽ thêm hospital, office, giao thông, v.v.
ACTIVE_SECTORS = ["school"]

SECTOR_META = {
    "school": {
        "label":        "Trường học PPP",
        "icon":         "🏫",
        "color":        "#0D7377",
        "sheet_tab":    "school",
    },
    # Giữ lại để kiến trúc sẵn sàng Phase 2:
    "hospital": {"label": "Bệnh viện PPP",  "icon": "🏥", "color": "#C0392B", "sheet_tab": "hospital"},
    "office":   {"label": "Trụ sở công PPP","icon": "🏛️", "color": "#1B3A6B", "sheet_tab": "office"},
}

# ── 4 Nguồn tin MVP ───────────────────────────────────────────────────────────
ACTIVE_SOURCES = [
    "muasamcong",
    "baodautu",
    "vneconomy",
    "tinnhanhchungkhoan",
]

# ── HTTP Headers chung ────────────────────────────────────────────────────────
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# ── Dashboard auth (MVP: password đơn giản) ───────────────────────────────────
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD", "pmc2026")
