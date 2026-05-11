"""
classifier/gemini.py
─────────────────────
Classifier 2 tầng theo Functional Spec v1.0, Phần 4.3.

Tầng 1 — Pre-filter local (miễn phí):
  Mỗi bài chạy qua sector.pre_filter(). Nếu không pass → bỏ, không gọi AI.

Tầng 2 — Gemini classification (có phí):
  Chỉ bài pass tầng 1 mới gửi Gemini. Output: JSON schema cố định.

Mục tiêu: tầng 1 lọc ≥ 70% bài, chi phí < 500 VNĐ/bài.
Cache: SHA256(title + content[:500]) — bài đã classify không gọi lại.
"""
import json
import re
import time
import logging
from typing import Optional

import db
from config import (
    GEMINI_API_KEY, GEMINI_MODEL, GEMINI_TEMPERATURE,
    GEMINI_MAX_TOKENS, GEMINI_PRICE_INPUT_PER_1M,
    GEMINI_PRICE_OUTPUT_PER_1M, USD_TO_VND,
)

log = logging.getLogger(__name__)

_client = None


def init_gemini() -> bool:
    """Khởi tạo Gemini client. Trả True nếu thành công."""
    global _client
    if GEMINI_API_KEY == "YOUR_GEMINI_API_KEY_HERE":
        log.warning("GEMINI_API_KEY chưa cấu hình — classifier sẽ bị bỏ qua")
        return False
    try:
        from google import genai
        _client = genai.Client(api_key=GEMINI_API_KEY)
        log.info(f"Gemini model: {GEMINI_MODEL}")
        return True
    except Exception as e:
        log.error(f"Không thể khởi tạo Gemini: {e}")
        return False


def _estimate_cost(input_tokens: int, output_tokens: int) -> tuple[float, float]:
    cost_usd = (
        input_tokens  / 1_000_000 * GEMINI_PRICE_INPUT_PER_1M +
        output_tokens / 1_000_000 * GEMINI_PRICE_OUTPUT_PER_1M
    )
    cost_vnd = cost_usd * USD_TO_VND
    return round(cost_usd, 6), round(cost_vnd, 0)


def _call_gemini(prompt: str) -> tuple[Optional[dict], int, int]:
    """
    Gọi Gemini, retry 3 lần với backoff 5s/15s/45s.
    Trả về (parsed_json, input_tokens, output_tokens).
    """
    global _client
    if not _client:
        return None, 0, 0

    from google import genai
    from google.genai import types

    for attempt in range(3):
        try:
            response = _client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=GEMINI_TEMPERATURE,
                    max_output_tokens=GEMINI_MAX_TOKENS,
                    response_mime_type="application/json",
                ),
            )
            raw = response.text.strip()
            raw = re.sub(r"^```json\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
            data = json.loads(raw)

            # Token usage
            usage = response.usage_metadata
            in_tok  = usage.prompt_token_count if usage else len(prompt) // 4
            out_tok = usage.candidates_token_count if usage else len(raw) // 4
            return data, in_tok, out_tok

        except json.JSONDecodeError as e:
            log.warning(f"Gemini JSON parse error (attempt {attempt+1}): {e}")
            return None, 0, 0
        except Exception as e:
            wait = [5, 15, 45][attempt]
            log.warning(f"Gemini API error (attempt {attempt+1}): {e} — retry in {wait}s")
            time.sleep(wait)

    return None, 0, 0


def classify_article(
    raw_article_id: int,
    title: str,
    content: str,
    sector,
) -> Optional[dict]:
    """
    Pipeline classify 1 bài:
      1. Tính content_hash — nếu đã classify thì bỏ qua (cache)
      2. Tầng 1: sector.pre_filter() — nếu fail thì bỏ
      3. Tầng 2: gọi Gemini
      4. Lưu kết quả vào classified_articles + api_costs

    Trả về dict kết quả Gemini hoặc None.
    """
    from sectors.base_sector import RawArticle as SectorArticle

    # ── Cache check ────────────────────────────────────────────────────────────
    chash = db.make_content_hash(title, content)
    if db.already_classified_by_hash(chash):
        log.debug(f"Cache hit — bỏ qua: {title[:60]}")
        return None

    # ── Tầng 1: Pre-filter local ───────────────────────────────────────────────
    art = SectorArticle(url="", title=title, source_name="", content=content)
    if not sector.pre_filter(art):
        log.debug(f"Pre-filter loại — không gọi Gemini: {title[:60]}")
        return None

    # ── Tầng 2: Gemini ─────────────────────────────────────────────────────────
    text_for_gemini = content[:2000] if content else ""
    prompt = sector.gemini_prompt(title, text_for_gemini)

    gemini_data, in_tok, out_tok = _call_gemini(prompt)
    if not gemini_data:
        return None

    # Ghi chi phí API
    cost_usd, cost_vnd = _estimate_cost(in_tok, out_tok)
    db.log_api_cost(
        model=GEMINI_MODEL,
        input_tokens=in_tok,
        output_tokens=out_tok,
        cost_usd=cost_usd,
        cost_vnd=cost_vnd,
        article_id=raw_article_id,
    )

    # ── Lưu kết quả classify ──────────────────────────────────────────────────
    record = {
        "raw_article_id":      raw_article_id,
        "sector":              gemini_data.get("sector", "other"),
        "is_ppp":              bool(gemini_data.get("is_ppp", False)),
        "project_type":        gemini_data.get("project_type", ""),
        "location_province":   gemini_data.get("location_province", ""),
        "estimated_value_vnd": gemini_data.get("estimated_value_vnd"),
        "bidding_deadline":    gemini_data.get("bidding_deadline"),
        "relevance_score":     int(gemini_data.get("relevance_score", 0)),
        "fm_opportunity_tags": gemini_data.get("fm_opportunity_tags", []),
        "summary_vi":          gemini_data.get("summary_vi", ""),
        "confidence":          float(gemini_data.get("confidence", 0)),
        "classifier_model":    GEMINI_MODEL,
        "content_hash":        chash,
    }

    db.insert_classified(record)
    log.info(
        f"  Classified [{record['sector']}] score={record['relevance_score']} "
        f"cost={cost_vnd:.0f}đ: {title[:60]}"
    )

    return record


def classify_batch(candidates: list[dict], sector) -> dict:
    """
    Classify danh sách bài candidate.
    candidates: list dict từ db.get_candidates_for_classify()
    Trả về stats dict.
    """
    stats = {"classified": 0, "filtered_by_pre": 0, "errors": 0, "cost_vnd": 0}

    for c in candidates:
        try:
            result = classify_article(
                raw_article_id=c["id"],
                title=c.get("title", ""),
                content=c.get("content", ""),
                sector=sector,
            )
            if result is None:
                stats["filtered_by_pre"] += 1
            else:
                stats["classified"] += 1
        except Exception as e:
            log.error(f"classify_article lỗi: {e}")
            stats["errors"] += 1

        time.sleep(1)  # rate limit Gemini

    try:
        stats["cost_vnd"] = db.get_api_cost_summary()["today"]["cost_vnd"]
    except Exception:
        pass

    return stats
