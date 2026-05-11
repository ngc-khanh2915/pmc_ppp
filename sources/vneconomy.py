"""
sources/vneconomy.py
─────────────────────
Nguồn 3: vneconomy.vn — VnEconomy (kinh tế vĩ mô, đầu tư công).
Chuyên mục cào: Đầu tư, Bất động sản, Tài chính.
"""
import logging
from urllib.parse import quote, urljoin
from typing import Optional

from sources.base_source import BaseSource, RawArticle
from config import MAX_PAGES

log = logging.getLogger(__name__)

BASE = "https://vneconomy.vn"

_SECTIONS = [
    "/dau-tu.htm",
    "/bat-dong-san.htm",
    "/tai-chinh.htm",
]
_SEARCH_QUERIES = [
    "trường học PPP", "xây dựng trường đầu tư công",
    "PPP giáo dục", "BOT trường học",
]


class VneconomySource(BaseSource):

    @property
    def source_name(self) -> str:
        return "vneconomy"

    @property
    def base_url(self) -> str:
        return BASE

    def fetch_list(self, lookback_days: int = 1) -> list[str]:
        urls = []
        for query in _SEARCH_QUERIES:
            for page in range(1, MAX_PAGES + 1):
                page_urls = self._search(query, page)
                urls.extend(page_urls)
                if not page_urls:
                    break
                self._polite_delay()
        for section in _SECTIONS:
            urls.extend(self._scrape_section(section))
            self._polite_delay()
        return list(dict.fromkeys(urls))

    def _search(self, query: str, page: int) -> list[str]:
        url = f"{BASE}/search?keywords={quote(query)}&page={page}"
        soup = self._http_get(url)
        if not soup:
            return []
        return self._extract_links(soup)

    def _scrape_section(self, section: str) -> list[str]:
        soup = self._http_get(BASE + section)
        if not soup:
            return []
        return self._extract_links(soup)

    def _extract_links(self, soup) -> list[str]:
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            text = a.get_text(strip=True)
            if len(text) < 15:
                continue
            if not href.startswith("http"):
                href = urljoin(BASE, href)
            if "vneconomy.vn" in href:
                links.append(href)
        return links

    def fetch_detail(self, url: str) -> Optional[RawArticle]:
        soup = self._http_get(url)
        if not soup:
            return None

        title_el = soup.select_one("h1, .article__title, .title")
        title = title_el.get_text(strip=True) if title_el else ""
        if not title:
            return None

        content = self._extract_text(soup)
        if len(content) < 100:
            return None

        date_el = soup.select_one("time, .article__time, .date")
        pub = self._parse_date(
            date_el.get("datetime") or date_el.get_text() if date_el else ""
        )

        return RawArticle(
            url=url,
            title=title,
            source_name=self.source_name,
            content=content,
            published_at=pub,
        )
