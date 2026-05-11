"""
pipeline.py
───────────
Orchestrator chính: scrape → pre-filter → classify → sync sheets.
Chạy trực tiếp: python pipeline.py
Hoặc được scheduler.py gọi mỗi ngày 06:00.
"""
import logging
import sys
from datetime import datetime

import db
from config import ACTIVE_SECTORS, ACTIVE_SOURCES, LOOKBACK_DAYS, FIRST_RUN_DAYS

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("logs/pipeline.log", encoding="utf-8"),
    ],
)
log = logging.getLogger(__name__)


def _is_first_run() -> bool:
    """Kiểm tra DB còn rỗng không — nếu có thì dùng lookback 30 ngày."""
    with db.get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) FROM raw_articles").fetchone()[0]
    return count == 0


def run_scrape(source_ids: list[str] = None, lookback_days: int = None) -> dict:
    """
    Bước 1-2: Scrape + Dedupe theo URL.
    Mỗi nguồn chạy độc lập — 1 nguồn fail không ảnh hưởng nguồn khác.
    """
    from sources import get_source

    source_ids   = source_ids or ACTIVE_SOURCES
    lookback_days = lookback_days or (FIRST_RUN_DAYS if _is_first_run() else LOOKBACK_DAYS)

    stats = {"articles_found": 0, "articles_new": 0, "errors": []}

    for sid in source_ids:
        log.info(f"▶ Scraping: {sid}")
        log_id = db.log_scrape_start(sid)
        found, new_count, error_msg = 0, 0, ""

        try:
            source   = get_source(sid)
            articles = source.run(lookback_days=lookback_days)
            found    = len(articles)

            for art in articles:
                row_id = db.insert_raw_article({
                    "url":          art.url,
                    "title":        art.title,
                    "content":      art.content,
                    "source_name":  art.source_name,
                    "published_at": art.published_at,
                    "raw_html":     art.raw_html,
                    "is_candidate": 0,
                })
                if row_id:
                    new_count += 1

            log.info(f"  {sid}: {found} tìm được, {new_count} bài mới")
            db.log_scrape_finish(log_id, found, new_count, "success")

        except Exception as e:
            error_msg = str(e)
            log.error(f"  {sid} FAILED: {e}")
            db.log_scrape_finish(log_id, found, new_count, "failed", error_msg)
            stats["errors"].append(f"{sid}: {error_msg}")

        stats["articles_found"] += found
        stats["articles_new"]   += new_count

    return stats


def run_prefilter(sector_ids: list[str] = None) -> dict:
    """
    Bước 3: Pre-filter bằng keyword — đánh dấu is_candidate.
    Chạy trên tất cả bài chưa được đánh dấu.
    """
    from sectors import get_sector

    sector_ids = sector_ids or ACTIVE_SECTORS
    stats = {"candidates": 0, "rejected": 0}

    with db.get_conn() as conn:
        rows = conn.execute("""
            SELECT id, title, content FROM raw_articles
            WHERE is_candidate = 0
              AND id NOT IN (SELECT raw_article_id FROM classified_articles)
        """).fetchall()

    log.info(f"Pre-filter: {len(rows)} bài chưa xử lý")

    for row in rows:
        from sectors.base_sector import RawArticle as SA
        art = SA(url="", title=row["title"] or "", source_name="", content=row["content"] or "")

        is_candidate = False
        for sid in sector_ids:
            sector = get_sector(sid)
            if sector.pre_filter(art):
                is_candidate = True
                break

        with db.get_conn() as conn:
            conn.execute(
                "UPDATE raw_articles SET is_candidate=?, updated_at=datetime('now') WHERE id=?",
                (1 if is_candidate else 0, row["id"])
            )

        if is_candidate:
            stats["candidates"] += 1
        else:
            stats["rejected"] += 1

    log.info(f"Pre-filter: {stats['candidates']} candidate, {stats['rejected']} loại")
    return stats


def run_classify(sector_ids: list[str] = None) -> dict:
    """
    Bước 4-5: Gọi Gemini classify các candidate chưa được xử lý.
    """
    from classifier.gemini import init_gemini, classify_batch
    from sectors import get_sector

    sector_ids = sector_ids or ACTIVE_SECTORS

    if not init_gemini():
        log.warning("Gemini chưa cấu hình — bỏ qua classify")
        return {"classified": 0, "filtered_by_pre": 0, "errors": 0}

    candidates = db.get_candidates_for_classify(limit=200)
    log.info(f"Classify: {len(candidates)} candidate")

    total_stats = {"classified": 0, "filtered_by_pre": 0, "errors": 0, "cost_vnd": 0}

    # Mỗi sector có thể classify khác nhau → chạy theo sector
    for sid in sector_ids:
        sector = get_sector(sid)
        stats  = classify_batch(candidates, sector)
        total_stats["classified"]      += stats["classified"]
        total_stats["filtered_by_pre"] += stats["filtered_by_pre"]
        total_stats["errors"]          += stats["errors"]
        total_stats["cost_vnd"]         = stats.get("cost_vnd", 0)

    log.info(
        f"Classify xong: {total_stats['classified']} bài, "
        f"chi phí hôm nay: {total_stats['cost_vnd']:,.0f}đ"
    )
    return total_stats


def run_sync_sheets() -> bool:
    """Bước 6: Push dữ liệu lên Google Sheets."""
    try:
        from sheets_sync import sync_all
        sync_all()
        return True
    except Exception as e:
        log.error(f"Sheets sync thất bại: {e}")
        return False


def run_pipeline(
    sector_ids:  list[str] = None,
    source_ids:  list[str] = None,
    push_sheets: bool = True,
) -> dict:
    """
    Chạy toàn bộ pipeline: scrape → pre-filter → classify → sync.
    Args:
        sector_ids:  sectors cần xử lý (None = tất cả ACTIVE_SECTORS)
        source_ids:  sources cần scrape (None = tất cả ACTIVE_SOURCES)
        push_sheets: có push Google Sheets không
    """
    sector_ids = sector_ids or ACTIVE_SECTORS
    source_ids = source_ids or ACTIVE_SOURCES

    log.info("=" * 60)
    log.info(f"PMC PPP Intelligence Pipeline — {datetime.now():%Y-%m-%d %H:%M}")
    log.info(f"Sectors: {sector_ids} | Sources: {source_ids}")
    log.info("=" * 60)

    result = {
        "scrape":    {},
        "prefilter": {},
        "classify":  {},
        "sheets_ok": False,
        "errors":    [],
    }

    # Bước 1-2: Scrape
    try:
        result["scrape"] = run_scrape(source_ids)
        result["errors"].extend(result["scrape"].get("errors", []))
    except Exception as e:
        log.error(f"Scrape phase failed: {e}")
        result["errors"].append(f"scrape: {e}")

    # Bước 3: Pre-filter
    try:
        result["prefilter"] = run_prefilter(sector_ids)
    except Exception as e:
        log.error(f"Pre-filter phase failed: {e}")
        result["errors"].append(f"prefilter: {e}")

    # Bước 4-5: Classify
    try:
        result["classify"] = run_classify(sector_ids)
    except Exception as e:
        log.error(f"Classify phase failed: {e}")
        result["errors"].append(f"classify: {e}")

    # Bước 6: Sync Sheets
    if push_sheets:
        result["sheets_ok"] = run_sync_sheets()

    # Tóm tắt
    scrape  = result["scrape"]
    cls     = result["classify"]
    log.info("=" * 60)
    log.info(
        f"KẾT QUẢ: {scrape.get('articles_found',0)} bài scrape | "
        f"{scrape.get('articles_new',0)} bài mới | "
        f"{cls.get('classified',0)} bài classify | "
        f"chi phí: {cls.get('cost_vnd',0):,.0f}đ"
    )
    if result["errors"]:
        log.warning(f"Lỗi: {result['errors']}")
    log.info("=" * 60)

    return result


if __name__ == "__main__":
    db.init_db()
    args = sys.argv[1:]
    sectors = args if args else None
    run_pipeline(sector_ids=sectors)
