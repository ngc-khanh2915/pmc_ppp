"""
sources/__init__.py
────────────────────
Registry nguồn tin. Thêm nguồn mới: import class → thêm vào _REGISTRY.
Không cần sửa code nguồn cũ.
"""
from sources.muasamcong         import MuasamcongSource
from sources.baodautu           import BaodautuSource
from sources.vneconomy          import VneconomySource
from sources.tinnhanhchungkhoan import TinnhanhSource

_REGISTRY: dict = {
    "muasamcong":         MuasamcongSource(),
    "baodautu":           BaodautuSource(),
    "vneconomy":          VneconomySource(),
    "tinnhanhchungkhoan": TinnhanhSource(),
    # Phase 2: thêm SoKHDT, BaoChinhPhu, v.v.
}


def get_source(source_id: str):
    if source_id not in _REGISTRY:
        raise ValueError(f"Source '{source_id}' chưa đăng ký. Có: {list(_REGISTRY)}")
    return _REGISTRY[source_id]


def all_sources() -> list:
    return list(_REGISTRY.values())


def source_ids() -> list[str]:
    return list(_REGISTRY.keys())
