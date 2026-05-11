# PMC PPP Intelligence Platform

Thu thập tự động dữ liệu dự án PPP từ 3 sector: Trường học, Bệnh viện, Trụ sở công.

## Cấu trúc thư mục

```
pmc_ppp_intel/
├── app.py                  ← Streamlit dashboard (chạy cái này)
├── pipeline.py             ← Orchestrator chính
├── scheduler.py            ← Chạy tự động hàng ngày
├── sheets_sync.py          ← Sync lên Google Sheets
├── db.py                   ← SQLite schema và helpers
├── config.py               ← Cấu hình toàn bộ (API keys, lịch chạy)
├── requirements.txt
│
├── sectors/                ← Mỗi loại hình = 1 file
│   ├── base_sector.py      ← Abstract class chung
│   ├── school.py           ← Trường học PPP
│   ├── hospital.py         ← Bệnh viện PPP
│   └── office.py           ← Trụ sở công PPP
│
└── sources/                ← Mỗi nguồn = 1 module
    ├── scraper_engine.py   ← HTTP engine dùng chung
    ├── muasamcong.py       ← Cổng đấu thầu quốc gia
    ├── newspapers.py       ← Báo chí tổng hợp
    └── so_khdt/
        └── base.py         ← 12 Sở KH&ĐT ưu tiên
```

---

## Cài đặt

### Bước 1: Cài thư viện

```bash
cd pmc_ppp_intel
pip install -r requirements.txt
```

### Bước 2: Cấu hình Gemini API

```bash
# Windows
set GEMINI_API_KEY=your_gemini_api_key_here

# Mac/Linux
export GEMINI_API_KEY=your_gemini_api_key_here
```

Lấy key tại: https://makersuite.google.com/app/apikey

### Bước 3: Cấu hình Google Sheets (tùy chọn)

1. Vào Google Cloud Console → IAM & Admin → Service Accounts
2. Tạo Service Account → Tạo key JSON → Tải về
3. Đặt tên file: `gservice_account.json` (cùng thư mục với app.py)
4. Tạo Google Spreadsheet mới → Share với email của Service Account (Editor)
5. Copy Spreadsheet ID từ URL (phần giữa /d/ và /edit)
6. Mở `config.py` → sửa `GSHEET_SPREADSHEET_ID`

---

## Chạy

### Chạy Dashboard Streamlit

```bash
streamlit run app.py
```

### Chạy Pipeline thủ công (test)

```bash
# Chạy tất cả sectors
python pipeline.py

# Chạy riêng một sector
python pipeline.py school
python pipeline.py hospital
python pipeline.py office
```

### Chạy Scheduler (tự động hàng ngày lúc 7:00)

```bash
# Chạy ngay một lần (test)
python scheduler.py --now

# Chạy liên tục theo lịch
python scheduler.py
```

---

## Thêm sector mới (ví dụ: Giao thông)

1. Tạo file `sectors/transport.py`, kế thừa `BaseSector`
2. Định nghĩa `SECTOR_ID`, `INCLUDE_KEYWORDS`, `gemini_extract_prompt()`, `fm_rate()`, `auto_priority()`
3. Import trong `sectors/__init__.py`
4. Thêm vào `ACTIVE_SECTORS` và `SECTOR_META` trong `config.py`

## Thêm Sở KH&ĐT mới

1. Tạo class mới trong `sources/so_khdt/base.py`, kế thừa `SoKHDTBase`
2. Định nghĩa `BASE_URL`, `TINH`, `PRIORITY`
3. Thêm instance vào `ALL_SO_KHDT` list

---

## Cấu trúc Google Sheets output

| Tab | Nội dung |
|-----|----------|
| 🏫 Trường học PPP | Tất cả dự án trường học |
| 🏥 Bệnh viện PPP | Tất cả dự án bệnh viện |
| 🏛️ Trụ sở công PPP | Tất cả dự án trụ sở |
| 📰 Raw Articles | Bài báo thô (500 gần nhất) |
| 📊 Tổng quan | KPI + lịch sử chạy |
