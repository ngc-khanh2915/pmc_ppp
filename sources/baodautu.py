"""
sources/baodautu.py
────────────────────
Nguồn 2: baodautu.vn — Báo Đầu tư (chuyên đề dự án, PPP).
Chuyên mục cào: Đầu tư, Đấu thầu, Bất động sản, Doanh nghiệp.
"""
import logging
from urllib.parse import quote, urljoin
from typing import Optional

from sources.base_source import BaseSource, RawArticle
from config import MAX_PAGES

log = logging.getLogger(__name__)

BASE = "https://baodautu.vn"

_SECTIONS = [
    "/dau-tu",
    "/dau-thau",
    "/bat-dong-san",
    "/doanh-nghiep",
]
_SEARCH_QUERIES = [
    "trường học PPP BOT", "xây dựng trường PPP",
    "giáo dục đầu tư công", "đấu thầu trường học",
]


class BaodautuSource(BaseSource):

    @property
    def source_name(self) -> str:
        return "baodautu"

    @property
    def base_url(self) -> str:
        return BASE

    def fetch_list(self, lookback_days: int = 1) -> list[str]:
        urls = []
        # Cào từ search
        for query in _SEARCH_QUERIES:
            for page in range(1, MAX_PAGES + 1):
                page_urls = self._search(query, page)
                urls.extend(page_urls)
                if not page_urls:
                    break
                self._polite_delay()
        # Cào từ chuyên mục
        for section in _SECTIONS:
            section_urls = self._scrape_section(section)
            urls.extend(section_urls)
            self._polite_delay()
        return list(dict.fromkeys(urls))

    def _search(self, query: str, page: int) -> list[str]:
        url = f"{BASE}/search?q={quote(query)}&page={page}"
        soup = self._http_get(url)
        if not soup:
            return []
        return self._extract_article_links(soup)

    def _scrape_section(self, section: str) -> list[str]:
        url = BASE + section
        soup = self._http_get(url)
        if not soup:
            return []
        return self._extract_article_links(soup)

    def _extract_article_links(self, soup) -> list[str]:
        links = []
        for item in soup.select("article, .article-item, .news-item, .post-item, .item, h3 a, h2 a"):
            a = item if item.name == "a" else item.select_one("a[href]")
            if not a:
                continue
            href = a.get("href", "")
            if not href or href == "#":
                continue
            if not href.startswith("http"):
                href = urljoin(BASE, href)
            if "baodautu.vn" in href and len(a.get_text(strip=True)) > 10:
                links.append(href)
        return links

    def fetch_detail(self, url: str) -> Optional[RawArticle]:
        soup = self._http_get(url)
        if not soup:
            return None

        title_el = soup.select_one("h1, .article-title, .post-title, .title")
        title = title_el.get_text(strip=True) if title_el else ""
        if not title:
            return None

        content = self._extract_text(soup)
        if len(content) < 100:
            return None

        date_el = soup.select_one("time, .date, .publish-date, .post-date, .article-date")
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
