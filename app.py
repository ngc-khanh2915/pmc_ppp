"""
app.py — PMC PPP Intelligence Platform v1.0
Dashboard Streamlit 2 view: Operational (BD/Marketing) + Executive (Ban Giám đốc)
Thêm: Admin panel (scraper status, cost, trigger thủ công)
Chạy: streamlit run app.py
"""
import threading
import pandas as pd
import streamlit as st
from datetime import datetime, date, timedelta

import db
from config import (
    SECTOR_META, ACTIVE_SECTORS, ACTIVE_SOURCES,
    RELEVANCE_THRESHOLD_HOT, RELEVANCE_THRESHOLD_HIGH,
    DASHBOARD_PASSWORD,
)

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="PMC PPP Intelligence",
    page_icon="🏗️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Branding: Midnight Executive palette ──────────────────────────────────────
# Navy #0B1E3F | Teal #00B7C2 | Gold #C9A227
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Arial');
  html, body, [class*="css"] { font-family: Arial, sans-serif; }

  /* KPI cards */
  [data-testid="stMetricValue"] { font-size: 2rem; font-weight: 700; }
  [data-testid="stMetricLabel"] { font-size: 0.85rem; color: #666; }

  /* HOT badge */
  .badge-hot {
    background: #C9A227; color: #fff;
    padding: 2px 10px; border-radius: 12px;
    font-size: 11px; font-weight: 700; letter-spacing: 1px;
  }
  .badge-high {
    background: #00B7C2; color: #fff;
    padding: 2px 8px; border-radius: 12px;
    font-size: 11px; font-weight: 700;
  }
  /* Section header */
  .section-header {
    background: #0B1E3F; color: #fff;
    padding: 8px 16px; border-radius: 6px;
    font-weight: 700; font-size: 1.1rem; margin-bottom: 12px;
  }
  /* Score pill */
  .score-pill {
    display: inline-block; border-radius: 4px;
    padding: 1px 6px; font-size: 12px; font-weight: 700;
  }
</style>
""", unsafe_allow_html=True)

# ── Auth đơn giản ──────────────────────────────────────────────────────────────
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not st.session_state.authenticated:
    st.title("🔐 PMC PPP Intelligence")
    pwd = st.text_input("Mật khẩu", type="password")
    if st.button("Đăng nhập"):
        if pwd == DASHBOARD_PASSWORD:
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("Sai mật khẩu!")
    st.stop()

# ── Init DB ────────────────────────────────────────────────────────────────────
db.init_db()

# ── Helpers ────────────────────────────────────────────────────────────────────

def score_badge(score: int) -> str:
    if score >= RELEVANCE_THRESHOLD_HOT:
        return f'<span class="badge-hot">🔥 HOT {score}</span>'
    if score >= RELEVANCE_THRESHOLD_HIGH:
        return f'<span class="badge-high">⭐ {score}</span>'
    return f"<span>{score}</span>"


def fmt_vnd(v) -> str:
    if v is None or v == "":
        return "—"
    try:
        n = int(v)
        if n >= 1_000_000_000_000:
            return f"{n/1e12:,.1f} nghìn tỷ"
        if n >= 1_000_000_000:
            return f"{n/1e9:,.1f} tỷ"
        if n >= 1_000_000:
            return f"{n/1e6:,.0f} triệu"
        return f"{n:,}"
    except Exception:
        return str(v)


@st.cache_data(ttl=120)
def load_articles(min_score=0, sector=None, source=None,
                  project_type=None, province=None,
                  date_from=None, date_to=None, search=None):
    return db.get_classified(
        min_score=min_score, sector=sector, source_name=source,
        project_type=project_type, province=province,
        date_from=str(date_from) if date_from else None,
        date_to=str(date_to) if date_to else None,
        search=search, limit=1000,
    )


def run_pipeline_async(sector_ids=None, source_ids=None, push_sheets=True):
    from pipeline import run_pipeline
    t = threading.Thread(
        target=run_pipeline,
        kwargs={"sector_ids": sector_ids, "source_ids": source_ids, "push_sheets": push_sheets},
        daemon=True,
    )
    t.start()
    return t


# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown(
        '<div style="background:#0B1E3F;padding:10px;border-radius:6px;text-align:center;">'
        '<span style="color:#C9A227;font-weight:700;font-size:1.2rem;">PMC PPP</span><br>'
        '<span style="color:#00B7C2;font-size:0.75rem;">Intelligence Platform v1.0</span>'
        '</div>',
        unsafe_allow_html=True,
    )
    st.markdown("---")

    view = st.radio(
        "Chọn giao diện",
        ["📊 Operational", "🎯 Executive", "⚙️ Admin"],
        label_visibility="collapsed",
    )

    st.markdown("---")
    st.markdown("**▶ Chạy Pipeline**")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🚀 Chạy", use_container_width=True):
            run_pipeline_async()
            st.success("Đang chạy nền!")
            st.cache_data.clear()
    with col2:
        if st.button("🔄 Refresh", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    # Mini stats sidebar
    st.markdown("---")
    try:
        today_count = db.count_raw_today()
        hot_week    = db.count_hot_this_week()
        cost        = db.get_api_cost_summary()
        st.metric("Bài hôm nay", today_count)
        st.metric("HOT tuần này", hot_week)
        st.metric("Chi phí hôm nay", f"{cost['today']['cost_vnd']:,.0f}đ")
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════════════════════
# VIEW 1 — OPERATIONAL (BD/Marketing)
# ══════════════════════════════════════════════════════════════════════════════
if view == "📊 Operational":
    st.markdown(
        '<div class="section-header">📊 Operational Dashboard — BD/Marketing</div>',
        unsafe_allow_html=True,
    )

    # ── Bộ lọc ────────────────────────────────────────────────────────────────
    with st.expander("🔍 Bộ lọc", expanded=True):
        c1, c2, c3, c4 = st.columns(4)
        f_sector  = c1.selectbox("Sector", ["Tất cả"] + ACTIVE_SECTORS,
                                 format_func=lambda x: SECTOR_META.get(x, {}).get("label", x) or x if x != "Tất cả" else x)
        f_type    = c2.selectbox("Loại dự án", ["Tất cả", "tender", "planning", "result", "news", "policy"])
        f_source  = c3.selectbox("Nguồn", ["Tất cả"] + ACTIVE_SOURCES)
        f_min_score = c4.slider("Score tối thiểu", 0, 100, 20, step=5)

        c5, c6, c7 = st.columns(3)
        f_province = c5.text_input("Tỉnh/TP", placeholder="VD: Hà Nội")
        f_date_from = c6.date_input("Từ ngày", value=date.today() - timedelta(days=30))
        f_date_to   = c7.date_input("Đến ngày", value=date.today())
        f_search    = st.text_input("🔎 Tìm kiếm toàn văn (tiêu đề + tóm tắt)", placeholder="PPP, trường học, Hà Nội...")

    articles = load_articles(
        min_score=f_min_score,
        sector=None if f_sector == "Tất cả" else f_sector,
        source=None if f_source == "Tất cả" else f_source,
        project_type=None if f_type == "Tất cả" else f_type,
        province=f_province or None,
        date_from=f_date_from,
        date_to=f_date_to,
        search=f_search or None,
    )

    # ── Quick stats sidebar trong view ────────────────────────────────────────
    total_hot = sum(1 for a in articles if (a.get("relevance_score") or 0) >= RELEVANCE_THRESHOLD_HOT)
    st.caption(
        f"**{len(articles)}** bài | "
        f"🔥 **{total_hot}** HOT | "
        f"Cập nhật: {datetime.now():%H:%M %d/%m/%Y}"
    )

    # ── Sidebar stats nhanh ───────────────────────────────────────────────────
    if articles:
        with st.sidebar:
            st.markdown("---")
            st.markdown("**📋 Thống kê nhanh**")
            # Top 5 tỉnh
            from collections import Counter
            provs = Counter(a.get("location_province") for a in articles if a.get("location_province"))
            for p, cnt in provs.most_common(5):
                st.caption(f"• {p}: {cnt} bài")

    # ── Bảng tin ──────────────────────────────────────────────────────────────
    if not articles:
        st.info("Không có bài nào phù hợp với bộ lọc hiện tại.")
    else:
        marked_fav      = db.get_marked_ids("favorite")
        marked_contacted = db.get_marked_ids("contacted")

        # Phân trang
        PAGE_SIZE = 20
        total_pages = max(1, (len(articles) - 1) // PAGE_SIZE + 1)
        page = st.number_input("Trang", min_value=1, max_value=total_pages, value=1, step=1)
        start = (page - 1) * PAGE_SIZE
        page_articles = articles[start : start + PAGE_SIZE]

        for a in page_articles:
            aid   = a.get("id", 0)
            score = a.get("relevance_score", 0)
            is_hot = score >= RELEVANCE_THRESHOLD_HOT
            title = a.get("raw_title") or a.get("title") or "—"

            with st.container():
                cols = st.columns([5, 1.5, 1.5, 1, 1])
                with cols[0]:
                    badge = score_badge(score)
                    fav_icon = "⭐" if aid in marked_fav else ""
                    ct_icon  = "📞" if aid in marked_contacted else ""
                    st.markdown(
                        f"{badge} {fav_icon}{ct_icon} **{title}**",
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        f"📰 {a.get('source_name','')} | "
                        f"📅 {(a.get('published_at') or '')[:10]} | "
                        f"📍 {a.get('location_province','—')} | "
                        f"🏷️ {a.get('project_type','—')}"
                    )
                with cols[1]:
                    st.write(fmt_vnd(a.get("estimated_value_vnd")))
                with cols[2]:
                    tags = a.get("fm_opportunity_tags", [])
                    st.caption(", ".join(tags[:3]) if tags else "—")
                with cols[3]:
                    # Nút yêu thích
                    fav_label = "★ Bỏ" if aid in marked_fav else "☆ Lưu"
                    if st.button(fav_label, key=f"fav_{aid}"):
                        if aid in marked_fav:
                            db.remove_mark(aid, "favorite")
                        else:
                            db.upsert_mark(aid, "favorite")
                        st.cache_data.clear()
                        st.rerun()
                with cols[4]:
                    ct_label = "📞 Bỏ" if aid in marked_contacted else "📞 Ghi"
                    if st.button(ct_label, key=f"ct_{aid}"):
                        if aid in marked_contacted:
                            db.remove_mark(aid, "contacted")
                        else:
                            db.upsert_mark(aid, "contacted")
                        st.cache_data.clear()
                        st.rerun()

                # Expandable: tóm tắt + link
                with st.expander("Xem tóm tắt"):
                    st.write(a.get("summary_vi") or "_Chưa có tóm tắt_")
                    if a.get("url"):
                        st.markdown(f"[🔗 Xem bài gốc]({a['url']})")
                st.divider()

        # Xuất CSV
        if st.button("⬇️ Xuất CSV"):
            df = pd.DataFrame(articles)
            csv = df.to_csv(index=False, encoding="utf-8-sig")
            st.download_button(
                "Tải về CSV",
                data=csv.encode("utf-8-sig"),
                file_name=f"pmc_ppp_{date.today()}.csv",
                mime="text/csv",
            )


# ══════════════════════════════════════════════════════════════════════════════
# VIEW 2 — EXECUTIVE (Ban Giám đốc)
# ══════════════════════════════════════════════════════════════════════════════
elif view == "🎯 Executive":
    st.markdown(
        '<div class="section-header">🎯 Executive Dashboard — Ban Giám đốc</div>',
        unsafe_allow_html=True,
    )

    # Chọn khoảng thời gian (duy nhất filter cho executive)
    col_t1, col_t2, _ = st.columns([2, 2, 6])
    exec_days = col_t1.selectbox("Khoảng thời gian", [7, 30, 90], format_func=lambda x: f"{x} ngày gần nhất")
    date_from_exec = date.today() - timedelta(days=exec_days)

    all_arts = load_articles(min_score=0, date_from=date_from_exec)
    hot_arts  = [a for a in all_arts if (a.get("relevance_score") or 0) >= RELEVANCE_THRESHOLD_HOT]

    # ── 4 KPI cards ───────────────────────────────────────────────────────────
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("📰 Tổng tin", len(all_arts), help=f"Trong {exec_days} ngày gần nhất")
    k2.metric("🔥 Tin HOT", len(hot_arts), help=f"Score ≥ {RELEVANCE_THRESHOLD_HOT}")

    total_value = sum(
        (a.get("estimated_value_vnd") or 0)
        for a in all_arts if a.get("estimated_value_vnd")
    )
    k3.metric(
        "💰 Tổng giá trị",
        f"{total_value/1e12:,.1f} nghìn tỷ" if total_value >= 1e12 else f"{total_value/1e9:,.0f} tỷ",
        help="Tổng giá trị ước tính các dự án"
    )

    provinces = {a.get("location_province") for a in all_arts if a.get("location_province")}
    k4.metric("📍 Số tỉnh", len(provinces))

    st.markdown("---")

    # ── 3 Biểu đồ ─────────────────────────────────────────────────────────────
    chart1, chart2 = st.columns(2)

    with chart1:
        st.subheader("📍 Phân bổ theo tỉnh/TP")
        prov_stats = db.get_province_stats()
        if prov_stats:
            df_prov = pd.DataFrame(prov_stats).head(15)
            st.bar_chart(df_prov.set_index("province")["count"])
        else:
            st.info("Chưa có dữ liệu tỉnh")

    with chart2:
        st.subheader("🗂️ Phân bổ theo loại dự án")
        type_stats = db.get_project_type_stats()
        if type_stats:
            df_type = pd.DataFrame(type_stats)
            st.bar_chart(df_type.set_index("project_type")["count"])
        else:
            st.info("Chưa có dữ liệu loại dự án")

    st.subheader("📈 Xu hướng theo tuần (12 tuần gần nhất)")
    trend = db.get_weekly_trend(12)
    if trend:
        df_trend = pd.DataFrame(trend).set_index("week")
        st.line_chart(df_trend["count"])
    else:
        st.info("Chưa đủ dữ liệu để vẽ trend")

    # ── Top 10 HOT ────────────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("🔥 Top 10 cơ hội HOT của kỳ")
    top10 = sorted(all_arts, key=lambda x: x.get("relevance_score", 0), reverse=True)[:10]
    if top10:
        rows = []
        for a in top10:
            rows.append({
                "Score":    a.get("relevance_score"),
                "Tiêu đề": (a.get("raw_title") or "")[:60],
                "Tỉnh":    a.get("location_province", "—"),
                "Loại":    a.get("project_type", "—"),
                "Giá trị": fmt_vnd(a.get("estimated_value_vnd")),
                "Nguồn":   a.get("source_name", "—"),
                "URL":     a.get("url", ""),
            })
        df_top = pd.DataFrame(rows)
        st.dataframe(df_top, hide_index=True, use_container_width=True)
    else:
        st.info("Chưa có tin HOT trong kỳ này.")


# ══════════════════════════════════════════════════════════════════════════════
# VIEW 3 — ADMIN PANEL
# ══════════════════════════════════════════════════════════════════════════════
elif view == "⚙️ Admin":
    st.markdown(
        '<div class="section-header">⚙️ Admin Panel — Quản trị & Vận hành</div>',
        unsafe_allow_html=True,
    )

    tab_status, tab_cost, tab_run, tab_logs = st.tabs([
        "📡 Trạng thái nguồn", "💰 Chi phí Gemini",
        "▶ Trigger thủ công", "📋 Log gần nhất",
    ])

    # ── Tab 1: Trạng thái nguồn ───────────────────────────────────────────────
    with tab_status:
        st.subheader("Trạng thái các nguồn tin")
        source_status = db.get_source_status()
        if source_status:
            df_src = pd.DataFrame(source_status)
            df_src["last_status"] = df_src["last_status"].map(
                lambda s: "✅ OK" if s == "success" else ("⚠️ " + str(s) if s else "—")
            )
            st.dataframe(
                df_src.rename(columns={
                    "source_name": "Nguồn", "last_run": "Lần chạy cuối",
                    "total_found": "Tổng tìm", "total_new": "Tổng mới",
                    "last_status": "Trạng thái", "last_error": "Lỗi",
                }),
                hide_index=True, use_container_width=True,
            )
        else:
            st.info("Chưa có lịch sử chạy. Bấm 'Trigger thủ công' để bắt đầu.")

        # Health check nhanh
        st.subheader("Kiểm tra nguồn (Health Check)")
        from sources import get_source
        h_cols = st.columns(len(ACTIVE_SOURCES))
        for i, sid in enumerate(ACTIVE_SOURCES):
            with h_cols[i]:
                if st.button(f"Check {sid}", key=f"hc_{sid}"):
                    ok, reason = get_source(sid).health_check()
                    if ok:
                        st.success(f"{sid}: ✅")
                    else:
                        st.error(f"{sid}: ❌ {reason}")

    # ── Tab 2: Chi phí Gemini ─────────────────────────────────────────────────
    with tab_cost:
        st.subheader("Chi phí Gemini API")
        cost = db.get_api_cost_summary()
        c1, c2, c3 = st.columns(3)
        c1.metric("Hôm nay",    f"{cost['today']['cost_vnd']:,.0f} đ",
                  f"{cost['today']['calls']} calls")
        c2.metric("7 ngày",     f"{cost['week']['cost_vnd']:,.0f} đ",
                  f"{cost['week']['calls']} calls")
        c3.metric("30 ngày",    f"{cost['month']['cost_vnd']:,.0f} đ",
                  f"{cost['month']['calls']} calls")

        # Chi tiết cost log
        with db.get_conn() as conn:
            cost_rows = conn.execute("""
                SELECT called_at, model, input_tokens, output_tokens,
                       cost_vnd, article_id
                FROM api_costs
                ORDER BY called_at DESC LIMIT 50
            """).fetchall()
        if cost_rows:
            st.dataframe(
                pd.DataFrame([dict(r) for r in cost_rows]).rename(columns={
                    "called_at": "Thời gian", "model": "Model",
                    "input_tokens": "Input tokens", "output_tokens": "Output tokens",
                    "cost_vnd": "Chi phí (đ)", "article_id": "Article ID",
                }),
                hide_index=True, use_container_width=True,
            )

    # ── Tab 3: Trigger thủ công ───────────────────────────────────────────────
    with tab_run:
        st.subheader("Trigger Pipeline thủ công")

        sel_sources = st.multiselect(
            "Chọn nguồn scrape",
            options=ACTIVE_SOURCES,
            default=ACTIVE_SOURCES,
        )
        sel_sectors = st.multiselect(
            "Chọn sector classify",
            options=ACTIVE_SECTORS,
            default=ACTIVE_SECTORS,
            format_func=lambda x: SECTOR_META.get(x, {}).get("label", x) or x,
        )
        do_sheets = st.checkbox("Sync Google Sheets sau khi xong", value=True)

        col_a, col_b, col_c = st.columns(3)

        with col_a:
            if st.button("🚀 Chạy toàn bộ", type="primary", use_container_width=True):
                if sel_sources and sel_sectors:
                    run_pipeline_async(sel_sectors, sel_sources, do_sheets)
                    st.success("Pipeline đang chạy nền!")
                    st.cache_data.clear()
                else:
                    st.warning("Chọn ít nhất 1 nguồn và 1 sector")

        with col_b:
            if st.button("📰 Chỉ Scrape", use_container_width=True):
                from pipeline import run_scrape
                with st.spinner("Đang scrape..."):
                    stats = run_scrape(sel_sources)
                st.success(f"Scrape xong: {stats['articles_new']} bài mới")
                st.cache_data.clear()

        with col_c:
            if st.button("📤 Chỉ Sync Sheets", use_container_width=True):
                from sheets_sync import sync_all
                with st.spinner("Đang sync..."):
                    sync_all()
                st.success("Sync hoàn tất!")

        st.markdown("---")
        st.subheader("Re-classify (force)")
        st.caption("Dùng khi thay đổi prompt Gemini hoặc muốn classify lại bài cũ.")
        if st.button("🔁 Chạy Classify ngay", use_container_width=True):
            from pipeline import run_classify
            with st.spinner("Đang classify..."):
                stats = run_classify(sel_sectors)
            st.success(
                f"Classify xong: {stats['classified']} bài | "
                f"Chi phí: {stats.get('cost_vnd',0):,.0f}đ"
            )
            st.cache_data.clear()

    # ── Tab 4: Log ────────────────────────────────────────────────────────────
    with tab_logs:
        st.subheader("Log scrape gần nhất")
        logs = db.get_scrape_logs(limit=50)
        if logs:
            df_log = pd.DataFrame(logs).rename(columns={
                "source_name": "Nguồn", "started_at": "Bắt đầu",
                "ended_at": "Kết thúc", "articles_found": "Tìm được",
                "articles_new": "Bài mới", "status": "Trạng thái",
                "error_message": "Lỗi",
            })
            st.dataframe(df_log, hide_index=True, use_container_width=True, height=400)
        else:
            st.info("Chưa có log")

        # Log file
        import os
        log_file = "logs/pipeline.log"
        if os.path.exists(log_file):
            st.subheader("Pipeline log (100 dòng cuối)")
            with open(log_file, encoding="utf-8") as f:
                lines = f.readlines()
            st.code("".join(lines[-100:]), language="log")
