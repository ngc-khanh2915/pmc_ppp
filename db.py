"""
db.py — SQLite schema + helper functions.
Schema theo đúng Functional Spec v1.0, Phần 5.
Mọi bảng có created_at và updated_at.
"""
import sqlite3
import json
import hashlib
import logging
from datetime import datetime
from typing import Optional

from config import DB_PATH

log = logging.getLogger(__name__)


# ── Kết nối ────────────────────────────────────────────────────────────────────

def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# ── Khởi tạo schema ────────────────────────────────────────────────────────────

def _migrate_old_schema(conn):
    """Drop bảng cũ nếu có schema không tương thích với v1.0."""
    old_tables = {t[0] for t in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()}

    if "raw_articles" in old_tables:
        cols = {c[1] for c in conn.execute("PRAGMA table_info(raw_articles)").fetchall()}
        if "source_name" not in cols:
            log.info("Phát hiện schema cũ — xóa raw_articles để tạo lại")
            conn.execute("DROP TABLE IF EXISTS raw_articles")

    for old_tbl in ("projects", "run_log"):
        if old_tbl in old_tables:
            log.info(f"Xóa bảng cũ: {old_tbl}")
            conn.execute(f"DROP TABLE IF EXISTS {old_tbl}")


def init_db():
    """Tạo toàn bộ schema nếu chưa tồn tại. Chạy khi app khởi động."""
    with get_conn() as conn:
        _migrate_old_schema(conn)
        conn.executescript("""
        -- ── Bảng raw_articles ─────────────────────────────────────────────────
        CREATE TABLE IF NOT EXISTS raw_articles (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            url          TEXT UNIQUE NOT NULL,
            title        TEXT,
            content      TEXT,
            source_name  TEXT,
            published_at TEXT,
            scraped_at   TEXT,
            raw_html     TEXT,
            is_candidate INTEGER DEFAULT 0,
            error_note   TEXT,
            created_at   TEXT DEFAULT (datetime('now')),
            updated_at   TEXT DEFAULT (datetime('now'))
        );

        -- ── Bảng classified_articles ──────────────────────────────────────────
        CREATE TABLE IF NOT EXISTS classified_articles (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            raw_article_id      INTEGER NOT NULL,
            sector              TEXT,
            is_ppp              INTEGER DEFAULT 0,
            project_type        TEXT,
            location_province   TEXT,
            estimated_value_vnd BIGINT,
            bidding_deadline    TEXT,
            relevance_score     INTEGER DEFAULT 0,
            fm_opportunity_tags TEXT,
            summary_vi          TEXT,
            confidence          REAL DEFAULT 0,
            classifier_model    TEXT,
            classified_at       TEXT,
            content_hash        TEXT,
            created_at          TEXT DEFAULT (datetime('now')),
            updated_at          TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (raw_article_id) REFERENCES raw_articles(id)
        );

        -- ── Bảng user_marks ───────────────────────────────────────────────────
        CREATE TABLE IF NOT EXISTS user_marks (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id INTEGER NOT NULL,
            mark_type  TEXT,
            user_id    TEXT DEFAULT 'admin',
            note       TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (article_id) REFERENCES classified_articles(id)
        );

        -- ── Bảng scrape_logs ──────────────────────────────────────────────────
        CREATE TABLE IF NOT EXISTS scrape_logs (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            source_name    TEXT,
            started_at     TEXT,
            ended_at       TEXT,
            articles_found INTEGER DEFAULT 0,
            articles_new   INTEGER DEFAULT 0,
            status         TEXT,
            error_message  TEXT
        );

        -- ── Bảng api_costs ────────────────────────────────────────────────────
        CREATE TABLE IF NOT EXISTS api_costs (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            called_at     TEXT,
            model         TEXT,
            input_tokens  INTEGER DEFAULT 0,
            output_tokens INTEGER DEFAULT 0,
            cost_usd      REAL DEFAULT 0,
            cost_vnd      REAL DEFAULT 0,
            article_id    INTEGER
        );

        -- ── Indexes ───────────────────────────────────────────────────────────
        CREATE UNIQUE INDEX IF NOT EXISTS idx_raw_url     ON raw_articles(url);
        CREATE        INDEX IF NOT EXISTS idx_raw_scraped ON raw_articles(scraped_at);
        CREATE        INDEX IF NOT EXISTS idx_raw_source  ON raw_articles(source_name);

        CREATE INDEX IF NOT EXISTS idx_cls_sector   ON classified_articles(sector);
        CREATE INDEX IF NOT EXISTS idx_cls_province ON classified_articles(location_province);
        CREATE INDEX IF NOT EXISTS idx_cls_score    ON classified_articles(relevance_score);
        CREATE INDEX IF NOT EXISTS idx_cls_date     ON classified_articles(classified_at);
        CREATE INDEX IF NOT EXISTS idx_cls_hash     ON classified_articles(content_hash);

        CREATE INDEX IF NOT EXISTS idx_log_source   ON scrape_logs(source_name, started_at);
        """)
    log.info(f"DB initialized: {DB_PATH}")


# ── Tiện ích ───────────────────────────────────────────────────────────────────

def make_content_hash(title: str, content: str) -> str:
    """SHA256 của title + 500 ký tự đầu content — dùng để cache Gemini."""
    raw = (title or "") + (content or "")[:500]
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ── raw_articles helpers ───────────────────────────────────────────────────────

def insert_raw_article(data: dict) -> Optional[int]:
    """
    Insert bài thô. Bỏ qua (IGNORE) nếu URL đã tồn tại.
    Trả về id của bài (mới hoặc đã có), None nếu lỗi.
    """
    sql = """
        INSERT OR IGNORE INTO raw_articles
            (url, title, content, source_name, published_at,
             scraped_at, raw_html, is_candidate, error_note)
        VALUES
            (:url, :title, :content, :source_name, :published_at,
             :scraped_at, :raw_html, :is_candidate, :error_note)
    """
    with get_conn() as conn:
        cur = conn.execute(sql, {
            "url":          data.get("url", ""),
            "title":        data.get("title", ""),
            "content":      data.get("content", ""),
            "source_name":  data.get("source_name", ""),
            "published_at": data.get("published_at", ""),
            "scraped_at":   datetime.now().isoformat(),
            "raw_html":     data.get("raw_html", ""),
            "is_candidate": 1 if data.get("is_candidate") else 0,
            "error_note":   data.get("error_note", ""),
        })
        if cur.rowcount:
            return cur.lastrowid
        row = conn.execute(
            "SELECT id FROM raw_articles WHERE url=?", (data.get("url"),)
        ).fetchone()
        return row["id"] if row else None


def url_exists(url: str) -> bool:
    with get_conn() as conn:
        return bool(
            conn.execute("SELECT 1 FROM raw_articles WHERE url=?", (url,)).fetchone()
        )


def get_candidates_for_classify(limit: int = 200) -> list[dict]:
    """Lấy bài pass pre-filter nhưng chưa được Gemini classify."""
    sql = """
        SELECT r.* FROM raw_articles r
        LEFT JOIN classified_articles c ON c.raw_article_id = r.id
        WHERE r.is_candidate = 1 AND c.id IS NULL
        ORDER BY r.scraped_at DESC
        LIMIT ?
    """
    with get_conn() as conn:
        rows = conn.execute(sql, (limit,)).fetchall()
    return [dict(r) for r in rows]


def already_classified_by_hash(hash_val: str) -> bool:
    with get_conn() as conn:
        return bool(
            conn.execute(
                "SELECT 1 FROM classified_articles WHERE content_hash=?", (hash_val,)
            ).fetchone()
        )


def count_raw_today() -> int:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM raw_articles WHERE date(scraped_at)=date('now')"
        ).fetchone()
    return row[0] if row else 0


# ── classified_articles helpers ────────────────────────────────────────────────

def insert_classified(data: dict) -> int:
    sql = """
        INSERT INTO classified_articles
            (raw_article_id, sector, is_ppp, project_type, location_province,
             estimated_value_vnd, bidding_deadline, relevance_score,
             fm_opportunity_tags, summary_vi, confidence,
             classifier_model, classified_at, content_hash)
        VALUES
            (:raw_article_id, :sector, :is_ppp, :project_type, :location_province,
             :estimated_value_vnd, :bidding_deadline, :relevance_score,
             :fm_opportunity_tags, :summary_vi, :confidence,
             :classifier_model, :classified_at, :content_hash)
    """
    tags = data.get("fm_opportunity_tags", [])
    with get_conn() as conn:
        cur = conn.execute(sql, {
            "raw_article_id":      data["raw_article_id"],
            "sector":              data.get("sector", "other"),
            "is_ppp":              1 if data.get("is_ppp") else 0,
            "project_type":        data.get("project_type", ""),
            "location_province":   data.get("location_province", ""),
            "estimated_value_vnd": data.get("estimated_value_vnd"),
            "bidding_deadline":    data.get("bidding_deadline"),
            "relevance_score":     int(data.get("relevance_score", 0)),
            "fm_opportunity_tags": json.dumps(tags if isinstance(tags, list) else [], ensure_ascii=False),
            "summary_vi":          data.get("summary_vi", ""),
            "confidence":          float(data.get("confidence", 0)),
            "classifier_model":    data.get("classifier_model", ""),
            "classified_at":       datetime.now().isoformat(),
            "content_hash":        data.get("content_hash", ""),
        })
        return cur.lastrowid


def get_classified(
    sector: Optional[str] = None,
    min_score: int = 0,
    source_name: Optional[str] = None,
    project_type: Optional[str] = None,
    province: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 500,
) -> list[dict]:
    conds = ["c.relevance_score >= ?"]
    params: list = [min_score]
    if sector:
        conds.append("c.sector = ?"); params.append(sector)
    if source_name:
        conds.append("r.source_name = ?"); params.append(source_name)
    if project_type:
        conds.append("c.project_type = ?"); params.append(project_type)
    if province:
        conds.append("c.location_province LIKE ?"); params.append(f"%{province}%")
    if date_from:
        conds.append("r.published_at >= ?"); params.append(date_from)
    if date_to:
        conds.append("r.published_at <= ?"); params.append(date_to)
    if search:
        conds.append("(r.title LIKE ? OR c.summary_vi LIKE ?)")
        params += [f"%{search}%", f"%{search}%"]

    where = "WHERE " + " AND ".join(conds)
    sql = f"""
        SELECT c.*, r.url, r.title AS raw_title,
               r.source_name, r.published_at, r.content
        FROM classified_articles c
        JOIN raw_articles r ON r.id = c.raw_article_id
        {where}
        ORDER BY c.relevance_score DESC, r.published_at DESC
        LIMIT ?
    """
    params.append(limit)
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()

    result = []
    for r in rows:
        d = dict(r)
        try:
            d["fm_opportunity_tags"] = json.loads(d.get("fm_opportunity_tags") or "[]")
        except Exception:
            d["fm_opportunity_tags"] = []
        result.append(d)
    return result


def get_classified_for_sync(min_score: int = 40) -> list[dict]:
    """Lấy bài để sync lên Google Sheets (score >= threshold)."""
    return get_classified(min_score=min_score, limit=2000)


def count_hot_this_week() -> int:
    from config import RELEVANCE_THRESHOLD_HOT
    with get_conn() as conn:
        row = conn.execute("""
            SELECT COUNT(*) FROM classified_articles c
            JOIN raw_articles r ON r.id = c.raw_article_id
            WHERE c.relevance_score >= ?
              AND r.published_at >= date('now', '-7 days')
        """, (RELEVANCE_THRESHOLD_HOT,)).fetchone()
    return row[0] if row else 0


def get_weekly_trend(weeks: int = 12) -> list[dict]:
    """Số tin classify được theo tuần (12 tuần gần nhất)."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT strftime('%Y-W%W', classified_at) AS week,
                   COUNT(*) AS count
            FROM classified_articles
            WHERE classified_at >= date('now', ? || ' days')
            GROUP BY week
            ORDER BY week
        """, (str(-weeks * 7),)).fetchall()
    return [dict(r) for r in rows]


def get_province_stats() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT location_province AS province,
                   COUNT(*) AS count,
                   SUM(COALESCE(estimated_value_vnd, 0)) AS total_value
            FROM classified_articles
            WHERE location_province != ''
              AND relevance_score >= 20
            GROUP BY location_province
            ORDER BY count DESC
        """).fetchall()
    return [dict(r) for r in rows]


def get_project_type_stats() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT project_type, COUNT(*) AS count
            FROM classified_articles
            WHERE project_type != ''
            GROUP BY project_type
            ORDER BY count DESC
        """).fetchall()
    return [dict(r) for r in rows]


# ── user_marks helpers ─────────────────────────────────────────────────────────

def upsert_mark(article_id: int, mark_type: str, user_id: str = "admin", note: str = ""):
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM user_marks WHERE article_id=? AND mark_type=? AND user_id=?",
            (article_id, mark_type, user_id)
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE user_marks SET note=? WHERE id=?",
                (note, existing["id"])
            )
        else:
            conn.execute(
                "INSERT INTO user_marks (article_id, mark_type, user_id, note) VALUES (?,?,?,?)",
                (article_id, mark_type, user_id, note)
            )


def remove_mark(article_id: int, mark_type: str, user_id: str = "admin"):
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM user_marks WHERE article_id=? AND mark_type=? AND user_id=?",
            (article_id, mark_type, user_id)
        )


def get_marked_ids(mark_type: str, user_id: str = "admin") -> set[int]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT article_id FROM user_marks WHERE mark_type=? AND user_id=?",
            (mark_type, user_id)
        ).fetchall()
    return {r["article_id"] for r in rows}


# ── scrape_logs helpers ────────────────────────────────────────────────────────

def log_scrape_start(source_name: str) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO scrape_logs (source_name, started_at, status) VALUES (?, datetime('now'), 'running')",
            (source_name,)
        )
        return cur.lastrowid


def log_scrape_finish(log_id: int, articles_found: int, articles_new: int,
                      status: str = "success", error: str = ""):
    with get_conn() as conn:
        conn.execute("""
            UPDATE scrape_logs SET
                ended_at=datetime('now'),
                articles_found=?, articles_new=?,
                status=?, error_message=?
            WHERE id=?
        """, (articles_found, articles_new, status, error, log_id))


def get_scrape_logs(limit: int = 50) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM scrape_logs ORDER BY started_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_source_status() -> list[dict]:
    """Trạng thái lần chạy cuối của từng nguồn."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT source_name,
                   MAX(started_at)     AS last_run,
                   SUM(articles_found) AS total_found,
                   SUM(articles_new)   AS total_new,
                   (SELECT status FROM scrape_logs s2
                    WHERE s2.source_name=s.source_name
                    ORDER BY started_at DESC LIMIT 1) AS last_status,
                   (SELECT error_message FROM scrape_logs s3
                    WHERE s3.source_name=s.source_name
                    ORDER BY started_at DESC LIMIT 1) AS last_error
            FROM scrape_logs s
            GROUP BY source_name
            ORDER BY source_name
        """).fetchall()
    return [dict(r) for r in rows]


# ── api_costs helpers ──────────────────────────────────────────────────────────

def log_api_cost(model: str, input_tokens: int, output_tokens: int,
                 cost_usd: float, cost_vnd: float, article_id: int = None):
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO api_costs
                (called_at, model, input_tokens, output_tokens, cost_usd, cost_vnd, article_id)
            VALUES (datetime('now'), ?, ?, ?, ?, ?, ?)
        """, (model, input_tokens, output_tokens, cost_usd, cost_vnd, article_id))


def get_api_cost_summary() -> dict:
    with get_conn() as conn:
        def _q(where):
            r = conn.execute(f"""
                SELECT COALESCE(SUM(cost_vnd),0),
                       COALESCE(SUM(input_tokens+output_tokens),0),
                       COUNT(*)
                FROM api_costs {where}
            """).fetchone()
            return {"cost_vnd": round(r[0], 0), "tokens": r[1], "calls": r[2]}
        return {
            "today": _q("WHERE date(called_at)=date('now')"),
            "week":  _q("WHERE called_at >= date('now','-7 days')"),
            "month": _q("WHERE called_at >= date('now','-30 days')"),
        }
