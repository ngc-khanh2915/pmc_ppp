"""
sources/so_khdt/base.py
────────────────────────
Base scraper cho tất cả Sở Kế hoạch & Đầu tư tỉnh thành.
Mỗi tỉnh thêm sau: tạo file so_khdt/ten_tinh.py kế thừa SoKHDTBase.
"""

import time
import logging
from urllib.parse import urljoin
from sources.scraper_engine import RawArticle, http_get, parse_date
from config import REQUEST_DELAY

log = logging.getLogger(__name__)


class SoKHDTBase:
    """
    Base class cho tất cả Sở KH&ĐT.
    Subclass chỉ cần định nghĩa BASE_URL, TINH, và các selector nếu cần.
    """
    BASE_URL: str = ""
    TINH: str = ""
    PRIORITY: int = 2  # 1=cao, 2=tb, 3=thấp

    # Selector trang danh mục dự án kêu gọi đầu tư
    PROJECT_LIST_PATH = "/vi/Du-an-keu-goi-dau-tu"
    PROJECT_LIST_SELECTOR = "tr, .project-item, li.project, .danh-muc-du-an"
    TITLE_SELECTOR = "td:first-child, .title, h3, a"

    def search_ppp_projects(self, sector_id: str,
                             keywords: list[str]) -> list[RawArticle]:
        """Cào danh mục dự án PPP từ trang Sở KH&ĐT."""
        articles = []
        urls_to_try = [
            self.BASE_URL + self.PROJECT_LIST_PATH,
            self.BASE_URL + "/vi/danh-muc-du-an-keu-goi-dau-tu",
            self.BASE_URL + "/tin-tuc/du-an-keu-goi-dau-tu",
        ]
        for url in urls_to_try:
            soup = http_get(url)
            if not soup:
                continue
            found = 0
            for item in soup.select(self.PROJECT_LIST_SELECTOR):
                text = item.get_text(strip=True)
                if not any(kw.lower() in text.lower() for kw in keywords[:5]):
                    continue
                a_el = item.select_one("a[href]")
                href = ""
                if a_el:
                    href = a_el["href"]
                    if not href.startswith("http"):
                        href = urljoin(self.BASE_URL, href)
                t_el = item.select_one(self.TITLE_SELECTOR)
                title = (t_el.get_text(strip=True) if t_el else text)[:200]
                articles.append(RawArticle(
                    source=f"skhdt.{self.TINH.lower().replace(' ','').replace('.','')}.gov.vn",
                    url=href or url,
                    title=title,
                    sector_hint=sector_id,
                    published_date=parse_date(""),
                ))
                found += 1
            if found:
                log.info(f"  Sở KH&ĐT {self.TINH}: {found} dự án tại {url}")
                break
            time.sleep(REQUEST_DELAY)
        return articles


# ── Các Sở KH&ĐT cụ thể ──────────────────────────────────────────────────────

class SoKHDT_HCM(SoKHDTBase):
    BASE_URL  = "https://www.dpi.hochiminhcity.gov.vn"
    TINH      = "TP. Hồ Chí Minh"
    PRIORITY  = 1
    PROJECT_LIST_PATH = "/TinTuc/dautubotbtbtoppp/Lists/Posts/Post.aspx?ID=58"


class SoKHDT_HaNoi(SoKHDTBase):
    BASE_URL  = "https://www.dpi.hanoi.gov.vn"
    TINH      = "Hà Nội"
    PRIORITY  = 1


class SoKHDT_BinhDuong(SoKHDTBase):
    BASE_URL  = "https://skhdt.binhduong.gov.vn"
    TINH      = "Bình Dương"
    PRIORITY  = 1


class SoKHDT_DongNai(SoKHDTBase):
    BASE_URL  = "https://skhdt.dongnai.gov.vn"
    TINH      = "Đồng Nai"
    PRIORITY  = 1


class SoKHDT_HaiPhong(SoKHDTBase):
    BASE_URL  = "https://skhdt.haiphong.gov.vn"
    TINH      = "Hải Phòng"
    PRIORITY  = 1


class SoKHDT_DaNang(SoKHDTBase):
    BASE_URL  = "https://www.dpi.danang.gov.vn"
    TINH      = "Đà Nẵng"
    PRIORITY  = 2


class SoKHDT_CanTho(SoKHDTBase):
    BASE_URL  = "https://skhdt.cantho.gov.vn"
    TINH      = "Cần Thơ"
    PRIORITY  = 2


class SoKHDT_BRVT(SoKHDTBase):
    BASE_URL  = "https://skhdt.baria-vungtau.gov.vn"
    TINH      = "Bà Rịa-Vũng Tàu"
    PRIORITY  = 2


class SoKHDT_LongAn(SoKHDTBase):
    BASE_URL  = "https://skhdt.longan.gov.vn"
    TINH      = "Long An"
    PRIORITY  = 2


class SoKHDT_NgheanAn(SoKHDTBase):
    BASE_URL  = "https://skhdt.nghean.gov.vn"
    TINH      = "Nghệ An"
    PRIORITY  = 3


class SoKHDT_ThanhHoa(SoKHDTBase):
    BASE_URL  = "https://skhdt.thanhhoa.gov.vn"
    TINH      = "Thanh Hóa"
    PRIORITY  = 3


class SoKHDT_KhanhHoa(SoKHDTBase):
    BASE_URL  = "https://skhdt.khanhhoa.gov.vn"
    TINH      = "Khánh Hòa"
    PRIORITY  = 3


# ── Registry tất cả Sở ────────────────────────────────────────────────────────
ALL_SO_KHDT = [
    SoKHDT_HCM(),
    SoKHDT_HaNoi(),
    SoKHDT_BinhDuong(),
    SoKHDT_DongNai(),
    SoKHDT_HaiPhong(),
    SoKHDT_DaNang(),
    SoKHDT_CanTho(),
    SoKHDT_BRVT(),
    SoKHDT_LongAn(),
    SoKHDT_NgheanAn(),
    SoKHDT_ThanhHoa(),
    SoKHDT_KhanhHoa(),
]


def scrape_all_so_khdt(sector_id: str, keywords: list[str],
                        min_priority: int = 2) -> list[RawArticle]:
    """
    Chạy tất cả Sở KH&ĐT theo mức ưu tiên.
    min_priority: 1=chỉ priority 1, 2=priority 1+2, 3=tất cả
    """
    all_articles = []
    for so in ALL_SO_KHDT:
        if so.PRIORITY > min_priority:
            continue
        try:
            results = so.search_ppp_projects(sector_id, keywords)
            all_articles.extend(results)
        except Exception as e:
            log.warning(f"Sở KH&ĐT {so.TINH} thất bại: {e}")
        time.sleep(REQUEST_DELAY * 2)
    log.info(f"  Sở KH&ĐT [{sector_id}]: {len(all_articles)} mục tổng")
    return all_articles
