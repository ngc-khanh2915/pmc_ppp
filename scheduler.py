"""
scheduler.py
────────────
Chạy pipeline tự động hàng ngày lúc 7:00 sáng.
Cách chạy:
  python scheduler.py          # chạy liên tục (production)
  python scheduler.py --now    # chạy ngay một lần (test)
  python scheduler.py --sector school   # chạy riêng một sector
"""

import sys
import logging
import schedule
import time
from datetime import datetime

import db
from config import SCHEDULE_TIME, ACTIVE_SECTORS
from pipeline import run_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [SCHEDULER] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/scheduler.log", encoding="utf-8"),
    ]
)
log = logging.getLogger(__name__)


def job(sectors=None):
    log.info(f"🚀 Pipeline triggered — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    try:
        result = run_pipeline(sector_ids=sectors)
        scrape = result.get("scrape", {})
        cls    = result.get("classify", {})
        log.info(
            f"✅ Pipeline hoàn tất: {scrape.get('articles_new', 0)} bài mới, "
            f"{cls.get('classified', 0)} bài classify"
        )
        if result.get("errors"):
            log.warning(f"Lỗi: {result['errors']}")
    except Exception as e:
        log.error(f"❌ Pipeline thất bại: {e}", exc_info=True)


if __name__ == "__main__":
    db.init_db()

    args = sys.argv[1:]

    # Chạy ngay (test mode)
    if "--now" in args:
        sector_arg = None
        if "--sector" in args:
            idx = args.index("--sector")
            sector_arg = [args[idx + 1]] if idx + 1 < len(args) else None
        log.info("Chế độ: chạy ngay một lần")
        job(sectors=sector_arg)
        sys.exit(0)

    # Chạy theo lịch
    log.info(f"PMC PPP Intelligence Scheduler khởi động")
    log.info(f"Lịch chạy: mỗi ngày lúc {SCHEDULE_TIME}")
    log.info(f"Sectors: {ACTIVE_SECTORS}")
    log.info("Nhấn Ctrl+C để dừng")

    schedule.every().day.at(SCHEDULE_TIME).do(job)

    # Chạy ngay lần đầu khi khởi động
    log.info("Chạy pipeline lần đầu khi khởi động...")
    job()

    while True:
        schedule.run_pending()
        time.sleep(60)
