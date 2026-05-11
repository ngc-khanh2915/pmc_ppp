"""
sources/muasamcong.py
─────────────────────
Nguồn 1: muasamcong.mpi.gov.vn — Cổng thông tin đấu thầu quốc gia.
Loại tin: Thông báo mời thầu, kế hoạch lựa chọn nhà thầu, kết quả lựa chọn nhà thầu.
"""
import logging
from urllib.parse import quote, urljoin
from typing import Optional

from sources.base_source import BaseSource, RawArticle
from config import MAX_PAGES

log = logging.getLogger(__name__)

BASE = "https://muasamcong.mpi.gov.vn"

# Search queries liên quan đến trường học PPP
_SCHOOL_QUERIES = [
    "trường học PPP", "xây dựng trường", "trường mầm non",
    "trường tiểu học", "giáo dục PPP", "đầu tư trường học",
]


class MuasamcongSource(BaseSource):

    @property
    def source_name(self) -> str:
        return "muasamcong"

    @property
    def base_url(self) -> str:
        return BASE

    def fetch_list(self, lookback_days: int = 1) -> list[str]:
        urls = []
        for query in _SCHOOL_QUERIES:
            for page in range(1, MAX_PAGES + 1):
                page_urls = self._search_page(query, page)
                urls.extend(page_urls)
                if not page_urls:
                    break
                self._polite_delay()
        return list(dict.fromkeys(urls))  # giữ thứ tự, bỏ trùng

    def _search_page(self, query: str, page: int) -> list[str]:
        encoded = quote(query)
        url = (
            f"{BASE}/web/guest/home/-/noticeManagement/list"
            f"?_noticeManagement_keywords={encoded}"
            f"&_noticeManagement_delta=20"
            f"&_noticeManagement_cur={page}"
        )
        soup = self._http_get(url)
        if not soup:
            return []

        found = []
        # Thử nhiều selector vì trang hay thay đổi layout
        items = soup.select(
            ".notice-item, .project-item, .search-result-item, article, li.item"
        )
        if items:
            for item in items:
                a = item.select_one("a[href]")
                if not a:
                    continue
                href = a["href"]
                if not href.startswith("http"):
                    href = urljoin(BASE, href)
                found.append(href)
        else:
            # Fallback: scan toàn bộ link trang
            for a in soup.find_all("a", href=True):
                title = a.get_text(strip=True)
                if len(title) < 15:
                    continue
                href = a["href"]
                if not href.startswith("http"):
                    href = urljoin(BASE, href)
                if "muasamcong" in href or "mpi.gov.vn" in href:
                    found.append(href)

        return found

    def fetch_detail(self, url: str) -> Optional[RawArticle]:
        soup = self._http_get(url)
        if not soup:
            return None

        # Tiêu đề
        title_el = soup.select_one("h1, h2, .notice-title, .project-name, .title")
        title = title_el.get_text(strip=True) if title_el else url.split("/")[-1]

        # Nội dung chính
        content = self._extract_text(soup)
        if not content:
            self._save_debug_html(url, str(soup))
            log.warning(f"[muasamcong] Không parse được nội dung: {url}")
            return None

        # Ngày đăng
        date_el = soup.select_one("time, .date, .publish-date, .post-date")
        pub = self._parse_date(
            date_el.get("datetime") or date_el.get_text() if date_el else ""
        )

        return RawArticle(
            url=url,
            title=title,
            source_name=self.source_name,
            content=content,
            published_at=pub,
            raw_html=str(soup)[:50_000],
        )
