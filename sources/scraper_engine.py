"""
sources/scraper_engine.py
──────────────────────────
Engine cào web dùng chung cho tất cả nguồn.
Các module nguồn (muasamcong.py, newspapers.py...) dùng các helper ở đây.
"""

import re
import time
import logging
import requests
from datetime import date
from bs4 import BeautifulSoup
from dataclasses import dataclass, field
from typing import Optional
from config import DEFAULT_HEADERS, REQUEST_TIMEOUT, REQUEST_DELAY

log = logging.getLogger(__name__)


@dataclass
class RawArticle:
    """Bài báo thô trước khi Gemini xử lý."""
    source:         str
    url:            str
    title:          str
    sector_hint:    str = "unknown"   # sector scraper đang chạy gợi ý
    summary:        str = ""
    full_text:      str = ""
    published_date: str = field(default_factory=lambda: date.today().isoformat())
    scraped_at:     str = field(default_factory=lambda: __import__('datetime').datetime.now().isoformat())
    is_relevant:    Optional[bool] = None


def http_get(url: str, timeout: int = REQUEST_TIMEOUT,
             extra_headers: dict = None) -> Optional[BeautifulSoup]:
    """
    GET request với retry 3 lần, exponential backoff.
    Trả về BeautifulSoup hoặc None nếu thất bại.
    """
    headers = {**DEFAULT_HEADERS, **(extra_headers or {})}
    for attempt in range(3):
        try:
            resp = requests.get(url, headers=headers, timeout=timeout)
            resp.raise_for_status()
            resp.encoding = resp.apparent_encoding or "utf-8"
            return BeautifulSoup(resp.text, "html.parser")
        except requests.exceptions.HTTPError as e:
            if e.response and e.response.status_code in [403, 404, 410]:
                log.debug(f"HTTP {e.response.status_code} - bỏ qua: {url}")
                return None
            log.warning(f"HTTP error attempt {attempt+1}: {e}")
        except Exception as e:
            log.warning(f"Request error attempt {attempt+1}: {type(e).__name__}: {e}")
        time.sleep(2 ** attempt)
    return None


def extract_article_text(soup: BeautifulSoup, max_chars: int = 3000) -> str:
    """Trích xuất văn bản chính từ trang bài báo, bỏ nav/footer/ads."""
    if not soup:
        return ""
    # Xóa các tag không cần
    for tag in soup(["nav", "footer", "script", "style", "aside",
                     "header", "iframe", "form", ".advertisement",
                     ".ads", ".related", ".comment"]):
        tag.decompose()
    # Ưu tiên thẻ chứa nội dung chính
    selectors = [
        "article", ".article-content", ".post-content", ".detail-content",
        ".content-detail", ".entry-content", "main", "#content", "#main",
    ]
    for sel in selectors:
        el = soup.select_one(sel)
        if el and len(el.get_text(strip=True)) > 200:
            text = el.get_text(separator=" ", strip=True)
            return re.sub(r"\s+", " ", text)[:max_chars]
    # Fallback: toàn bộ body
    text = soup.get_text(separator=" ", strip=True)
    return re.sub(r"\s+", " ", text)[:max_chars]


def parse_date(raw: str) -> str:
    """
    Cố gắng parse chuỗi ngày từ nhiều format khác nhau.
    Trả về ISO date string hoặc ngày hôm nay nếu parse thất bại.
    """
    if not raw:
        return date.today().isoformat()
    import re as _re
    from datetime import datetime as dt
    raw = raw.strip()
    formats = [
        "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y",
        "%d/%m/%Y %H:%M", "%Y-%m-%dT%H:%M:%S",
        "%d tháng %m năm %Y",
    ]
    for fmt in formats:
        try:
            return dt.strptime(raw[:20], fmt).date().isoformat()
        except ValueError:
            continue
    # Tìm pattern dd/mm/yyyy trong chuỗi
    m = _re.search(r"(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})", raw)
    if m:
        try:
            return dt(int(m.group(3)), int(m.group(2)), int(m.group(1))).date().isoformat()
        except ValueError:
            pass
    return date.today().isoformat()


def deduplicate(articles: list[RawArticle]) -> list[RawArticle]:
    """Loại bỏ bài trùng URL."""
    seen, unique = set(), []
    for a in articles:
        key = (a.url or a.title or "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            unique.append(a)
    return unique


def fetch_fulltext_batch(articles: list[RawArticle],
                          max_articles: int = 30,
                          delay: float = REQUEST_DELAY) -> list[RawArticle]:
    """Fetch full text cho batch articles, giới hạn số lượng."""
    for i, art in enumerate(articles[:max_articles]):
        if art.url and not art.full_text:
            soup = http_get(art.url)
            if soup:
                articles[i].full_text = extract_article_text(soup)
            time.sleep(delay)
    return articles
