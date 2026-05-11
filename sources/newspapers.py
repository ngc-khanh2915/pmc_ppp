"""
sources/newspapers.py
──────────────────────
Cào tin từ các báo kinh tế/đầu tư.
Mỗi báo có cấu trúc HTML khác nhau → xử lý riêng từng site.
"""

import time
import logging
from sources.scraper_engine import RawArticle, http_get, parse_date
from config import MAX_PAGES_PER_SOURCE, REQUEST_DELAY

log = logging.getLogger(__name__)


def _generic_news_scraper(base_url: str, source_name: str,
                           query: str, sector_id: str,
                           max_pages: int = MAX_PAGES_PER_SOURCE) -> list[RawArticle]:
    """Scraper chung cho các báo có trang search chuẩn."""
    from urllib.parse import quote
    articles = []
    for page in range(1, max_pages + 1):
        url = f"{base_url}/search?q={quote(query)}&page={page}"
        soup = http_get(url)
        if not soup:
            break
        found_any = False
        for item in soup.select("article, .article-item, .news-item, .post-item, .item"):
            t_el = item.select_one("h2,h3,.title,a[title]")
            if not t_el:
                continue
            title = t_el.get("title") or t_el.get_text(strip=True)
            if len(title) < 10:
                continue
            a_el = item.select_one("a[href]")
            href = a_el["href"] if a_el else ""
            if href and not href.startswith("http"):
                href = base_url + href
            d_el = item.select_one("time,.date,.post-date,.publish-date")
            pub = parse_date(
                d_el.get("datetime") or d_el.get_text() if d_el else ""
            )
            s_el = item.select_one("p,.description,.excerpt,.summary,.sapo")
            summary = s_el.get_text(strip=True)[:400] if s_el else ""
            articles.append(RawArticle(
                source=source_name, url=href, title=title,
                sector_hint=sector_id, summary=summary,
                published_date=pub,
            ))
            found_any = True
        if not found_any:
            break
        time.sleep(REQUEST_DELAY)
    return articles


# ── Báo chuyên biệt (selector tùy chỉnh nếu generic không đủ) ─────────────────

def scrape_baodautu(query: str, sector_id: str) -> list[RawArticle]:
    return _generic_news_scraper(
        "https://baodautu.vn", "baodautu.vn", query, sector_id
    )


def scrape_tinnhanh(query: str, sector_id: str) -> list[RawArticle]:
    return _generic_news_scraper(
        "https://www.tinnhanhchungkhoan.vn",
        "tinnhanhchungkhoan.vn", query, sector_id
    )


def scrape_baochinhphu(query: str, sector_id: str) -> list[RawArticle]:
    return _generic_news_scraper(
        "https://baochinhphu.vn", "baochinhphu.vn", query, sector_id
    )


def scrape_vneconomy(query: str, sector_id: str) -> list[RawArticle]:
    return _generic_news_scraper(
        "https://vneconomy.vn", "vneconomy.vn", query, sector_id
    )


def scrape_cafef(query: str, sector_id: str) -> list[RawArticle]:
    return _generic_news_scraper(
        "https://cafef.vn", "cafef.vn", query, sector_id
    )


# ── Entry point ────────────────────────────────────────────────────────────────

NEWSPAPER_SCRAPERS = [
    scrape_baodautu,
    scrape_tinnhanh,
    scrape_baochinhphu,
    scrape_vneconomy,
    scrape_cafef,
]


def scrape_all_newspapers(sector_id: str, queries: list[str]) -> list[RawArticle]:
    """
    Chạy tất cả newspaper scrapers cho một sector.
    Giới hạn: mỗi báo × top 3 queries để tránh quá tải.
    """
    all_articles = []
    top_queries = queries[:3]  # top 3 queries quan trọng nhất

    for fn in NEWSPAPER_SCRAPERS:
        source_name = fn.__name__.replace("scrape_", "")
        for query in top_queries:
            try:
                results = fn(query, sector_id)
                all_articles.extend(results)
                log.info(f"  {source_name} | '{query}': {len(results)} bài")
            except Exception as e:
                log.warning(f"  {source_name} | '{query}' thất bại: {e}")
            time.sleep(REQUEST_DELAY)

    log.info(f"  Newspapers [{sector_id}]: {len(all_articles)} bài tổng")
    return all_articles
