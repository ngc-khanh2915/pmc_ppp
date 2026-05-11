"""
sources/base_source.py
──────────────────────
BaseSource — interface chung cho mọi nguồn tin.
Thêm nguồn mới: tạo file → kế thừa BaseSource → đăng ký trong __init__.py.
Không sửa file này khi thêm nguồn mới.
"""
import time
import logging
import random
import requests
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

from bs4 import BeautifulSoup
from config import DEFAULT_HEADERS, REQUEST_TIMEOUT, REQUEST_DELAY_MIN, REQUEST_DELAY_MAX, DEBUG_DIR

log = logging.getLogger(__name__)


@dataclass
class RawArticle:
    """Bài báo thô trả về từ scraper, trước khi vào DB."""
    url:          str
    title:        str
    source_name:  str
    content:      str = ""
    published_at: str = field(default_factory=lambda: date.today().isoformat())
    raw_html:     str = ""


class BaseSource(ABC):
    """
    Abstract base class cho mọi nguồn tin.

    Thêm nguồn mới:
      1. Tạo sources/ten_nguon.py, kế thừa BaseSource
      2. Implement fetch_list() và fetch_detail()
      3. Đăng ký trong sources/__init__.py
    """

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Tên định danh nguồn: 'muasamcong' | 'baodautu' | ..."""
        ...

    @property
    @abstractmethod
    def base_url(self) -> str:
        """URL gốc của trang."""
        ...

    @abstractmethod
    def fetch_list(self, lookback_days: int = 1) -> list[str]:
        """
        Lấy danh sách URL bài viết mới.
        Args:
            lookback_days: lấy tin trong N ngày gần nhất
        Returns:
            list URL (str), có pagination nếu cần
        """
        ...

    @abstractmethod
    def fetch_detail(self, url: str) -> Optional[RawArticle]:
        """
        Lấy nội dung chi tiết 1 bài.
        Returns:
            RawArticle hoặc None nếu lỗi
        """
        ...

    def health_check(self) -> tuple[bool, str]:
        """
        Kiểm tra nguồn còn hoạt động không.
        Returns:
            (True, "") hoặc (False, lý do lỗi)
        """
        try:
            resp = requests.get(
                self.base_url,
                headers=DEFAULT_HEADERS,
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code < 400:
                return True, ""
            return False, f"HTTP {resp.status_code}"
        except Exception as e:
            return False, str(e)

    def run(self, lookback_days: int = 1) -> list[RawArticle]:
        """
        Pipeline đầy đủ: fetch_list → fetch_detail → deduplicate.
        Được gọi bởi pipeline.py.
        """
        import db
        urls = self.fetch_list(lookback_days)
        log.info(f"[{self.source_name}] {len(urls)} URLs từ fetch_list")

        articles, seen_urls = [], set()
        for url in urls:
            if url in seen_urls:
                continue
            seen_urls.add(url)

            # Bỏ qua URL đã có trong DB
            if db.url_exists(url):
                continue

            article = self.fetch_detail(url)
            if article:
                articles.append(article)

            self._polite_delay()

        log.info(f"[{self.source_name}] {len(articles)} bài mới")
        return articles

    # ── Shared utilities ───────────────────────────────────────────────────────

    def _polite_delay(self):
        """Delay ngẫu nhiên 1-3 giây để tránh rate limit."""
        time.sleep(random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX))

    def _http_get(self, url: str, extra_headers: dict = None) -> Optional[BeautifulSoup]:
        """
        GET với retry 3 lần, exponential backoff.
        HTTP 4xx (trừ 429): bỏ qua.
        HTTP 429/5xx: dừng và retry lần chạy sau.
        """
        headers = {**DEFAULT_HEADERS, **(extra_headers or {})}
        for attempt in range(3):
            try:
                resp = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
                if resp.status_code == 429:
                    log.warning(f"[{self.source_name}] 429 rate limit — dừng nguồn này")
                    return None
                if resp.status_code >= 500:
                    log.warning(f"[{self.source_name}] {resp.status_code} — retry {attempt+1}")
                    time.sleep(5 ** attempt)
                    continue
                resp.raise_for_status()
                resp.encoding = resp.apparent_encoding or "utf-8"
                return BeautifulSoup(resp.text, "html.parser")
            except requests.exceptions.HTTPError as e:
                code = e.response.status_code if e.response else 0
                if code in (403, 404, 410):
                    log.debug(f"HTTP {code} skip: {url}")
                    return None
                log.warning(f"[{self.source_name}] HTTP error attempt {attempt+1}: {e}")
            except Exception as e:
                log.warning(f"[{self.source_name}] Request error attempt {attempt+1}: {e}")
                if attempt < 2:
                    time.sleep(5 * (attempt + 1))
        return None

    def _save_debug_html(self, url: str, html: str):
        """Lưu HTML raw vào debug/ khi parse lỗi."""
        try:
            fname = url.replace("https://", "").replace("/", "_")[:80] + ".html"
            (DEBUG_DIR / fname).write_text(html, encoding="utf-8")
        except Exception:
            pass

    @staticmethod
    def _extract_text(soup: BeautifulSoup, max_chars: int = 3000) -> str:
        """Trích nội dung chính, bỏ nav/footer/ads, giới hạn ký tự."""
        import re
        if not soup:
            return ""
        for tag in soup(["nav", "footer", "script", "style", "aside",
                         "header", "iframe", "form"]):
            tag.decompose()
        for sel in ["article", ".article-content", ".post-content",
                    ".detail-content", ".content-detail", "main", "#content"]:
            el = soup.select_one(sel)
            if el and len(el.get_text(strip=True)) > 200:
                return re.sub(r"\s+", " ", el.get_text(separator=" ", strip=True))[:max_chars]
        text = soup.get_text(separator=" ", strip=True)
        return re.sub(r"\s+", " ", text)[:max_chars]

    @staticmethod
    def _parse_date(raw: str) -> str:
        """Parse chuỗi ngày nhiều format → ISO date. Fallback = hôm nay."""
        import re
        if not raw:
            return date.today().isoformat()
        raw = raw.strip()
        for fmt in ["%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y",
                    "%d/%m/%Y %H:%M", "%Y-%m-%dT%H:%M:%S",
                    "%d tháng %m năm %Y"]:
            try:
                return datetime.strptime(raw[:20], fmt).date().isoformat()
            except ValueError:
                pass
        m = re.search(r"(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})", raw)
        if m:
            try:
                return datetime(int(m.group(3)), int(m.group(2)),
                                int(m.group(1))).date().isoformat()
            except ValueError:
                pass
        return date.today().isoformat()

    def __repr__(self) -> str:
        return f"<Source: {self.source_name} — {self.base_url}>"
