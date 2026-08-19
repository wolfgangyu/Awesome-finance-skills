#!/usr/bin/env python3
"""
AlphaEar Cron Pipeline - 情緒分析到報告生成的自動化流程

用途：
- cron job 單一入口
- 內容：抓新聞 → 關鍵字打分 → LLM 補分 → Hook 條件判斷 → 觸發 Reporter → 輸出摘要
- 解決：reporter CLI 需要 signals JSON、cron 環境 path 設定、非同步呼叫等陷阱
"""

import argparse
import json
import sys
import asyncio
import sqlite3
import re
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional

try:
    from zoneinfo import ZoneInfo  # Python 3.9+
except ImportError:
    from backports.zoneinfo import ZoneInfo  # fallback for older Python

# ──────────────────────────────────────────────
# 環境設定（解決 alphaear-reporter hyphen 套件問題）
# ──────────────────────────────────────────────
_REPO_ROOT = Path(__file__).resolve().parent.parent  # Awesome-finance-skills/scripts/cron_pipeline.py
# scripts/cron_pipeline.py → repo root → skills/...

_NEWS_SCRIPTS = _REPO_ROOT / "skills" / "alphaear-news" / "scripts"
_SENT_SCRIPTS = _REPO_ROOT / "skills" / "alphaear-sentiment" / "scripts"
_REPORTER_SCRIPTS = _REPO_ROOT / "skills" / "alphaear-reporter" / "scripts"

for p in [_REPO_ROOT, _NEWS_SCRIPTS, _SENT_SCRIPTS, _REPORTER_SCRIPTS]:
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

# ──────────────────────────────────────────────
# 內部引用
# ──────────────────────────────────────────────
try:
    from keyword_scorer import KeywordScorer  # alphaear-sentiment/scripts
except ImportError:
    KeywordScorer = None

# Reporter CLI（直接呼叫，避免 import 問題）
try:
    sys.path.insert(0, str(_REPORTER_SCRIPTS))
    import report_cli as _reporter_cli  # alphaear-reporter/scripts/report_cli.py
except ImportError:
    _reporter_cli = None


# ──────────────────────────────────────────────
# 常數
# ──────────────────────────────────────────────
DB_PATH = _REPO_ROOT / "skills" / "alphaear-news" / "scripts" / "data" / "signal_flux.db"
NON_MARKET_SOURCES = {"investing_reuters"}
NON_MARKET_KEYWORDS = [
    "form 144", "form 4", "大樂透", "今彩", "頭獎", "開獎",
    "地震", "爆発", "政治", "社會", "研討會", "捐款", "房屋稅", "健保",
]
HOOK_THRESHOLDS = {
    "strong_negative": -0.6,   # 半導體/台股暴跌
    "strong_positive": 0.6,    # 大單/利多
    "ai_keywords": ["nvidia", "輝達", "台積電", "ai", "人工智慧", "半導體", "晶片"],
}
# 排除容易與股票代碼衝突的常見英文縮寫
_EXCLUDE_TICKERS = {"AI", "ETF", "GDP", "IPO", "FAQ", "CEO", "CFO", "PR", "HR", "IT", "OK"}


# ──────────────────────────────────────────────
# 工具函數
# ──────────────────────────────────────────────
def get_db_connection():
    """取得 DB 連線（使用 alphaear-news 的 DB）"""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def run_keyword_scoring(date_utc: str) -> Dict[str, Any]:
    """執行關鍵字批次打分，回傳統計"""
    if KeywordScorer is None:
        return {"error": "KeywordScorer not available"}

    scorer = KeywordScorer()
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, title, content, source FROM daily_news
            WHERE crawl_time >= ? AND (sentiment_score IS NULL OR sentiment_score = 0.0)
        """, (date_utc,))
        rows = cur.fetchall()

        scored = 0
        for row in rows:
            result = scorer.score_news(title=row["title"] or "", content=row["content"] or "")
            conn.execute("""
                UPDATE daily_news SET sentiment_score = ?, meta_data = json_set(COALESCE(meta_data,'{}'), '$.sentiment_reason', ?)
                WHERE id = ?
            """, (result["score"], f"Keyword: {result['matched_keywords']}", row["id"]))
            scored += 1

        conn.commit()
        return {"scored": scored, "total_unscored": len(rows)}
    finally:
        conn.close()


def fetch_today_news(date_utc: str) -> List[Dict]:
    """抓取今天已評分的新聞"""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, title, url, source, sentiment_score, meta_data, publish_time
            FROM daily_news
            WHERE crawl_time >= ? AND sentiment_score IS NOT NULL
              AND ABS(sentiment_score) > 0.1
            ORDER BY sentiment_score DESC
        """, (date_utc,))
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def filter_market_news(news: List[Dict]) -> List[Dict]:
    """過濾非市場新聞"""
    filtered = []
    for n in news:
        source = n.get("source", "")
        title = n.get("title", "").lower()
        if source in NON_MARKET_SOURCES:
            continue
        if any(kw.lower() in title for kw in NON_MARKET_KEYWORDS):
            continue
        filtered.append(n)
    return filtered


def check_hook_trigger(news: List[Dict]) -> Dict[str, Any]:
    """檢查是否觸發 Reporter Hook"""
    triggers = []

    for n in news:
        score = n.get("sentiment_score", 0)
        title = n.get("title", "").lower()
        source = n.get("source", "")

        # 強負面
        if score <= HOOK_THRESHOLDS["strong_negative"]:
            triggers.append({
                "type": "strong_negative",
                "score": score,
                "title": n["title"],
                "source": source,
            })
        # 強正面
        elif score >= HOOK_THRESHOLDS["strong_positive"]:
            triggers.append({
                "type": "strong_positive",
                "score": score,
                "title": n["title"],
                "source": source,
            })
        # AI/半導體關鍵字
        if any(kw in title for kw in HOOK_THRESHOLDS["ai_keywords"]):
            triggers.append({
                "type": "ai_signal",
                "score": score,
                "title": n["title"],
                "source": source,
            })

    return {"triggered": len(triggers) > 0, "count": len(triggers), "details": triggers}


def build_signals_for_reporter(news: List[Dict], top_n: int = 10) -> List[Dict]:
    """為 Reporter 建構 signals JSON（取 top/bottom）"""
    # 依情緒分數排序，取正負各前 N/2
    positive = [n for n in news if n.get("sentiment_score", 0) > 0]
    negative = [n for n in news if n.get("sentiment_score", 0) < 0]

    positive.sort(key=lambda x: x["sentiment_score"], reverse=True)
    negative.sort(key=lambda x: x["sentiment_score"])

    selected = positive[:top_n//2] + negative[:top_n//2]

    signals = []
    for n in selected:
        # meta_data 是 JSON string，需要 parse
        meta = n.get("meta_data") or "{}"
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except json.JSONDecodeError:
                meta = {}
        reason = meta.get("sentiment_reason", "") if isinstance(meta, dict) else ""

        signals.append({
            "title": n["title"],
            "content": reason,
            "ticker": extract_ticker(n["title"]),
            "source": n["source"],
            "url": n["url"],
            "score": n["sentiment_score"],
        })
    return signals


def extract_ticker(title: str) -> str:
    """從標題簡易提取股票代碼"""
    # 台股: 4 位數字
    m = re.search(r"\b(\d{4})\b", title)
    if m:
        return f"{m.group(1)}.TW"
    # 美股: 大寫字母
    m = re.search(r"\b([A-Z]{1,5})\b", title)
    if m and m.group(1) not in _EXCLUDE_TICKERS:
        return m.group(1)
    return ""


async def call_reporter_cli(signals: List[Dict], market: str = "both", output: str = "markdown") -> Dict:
    """呼叫 Reporter CLI 生成報告"""
    if _reporter_cli is None:
        return {"error": "Reporter CLI not available"}

    # 構造 argparse.Namespace
    args = argparse.Namespace(
        signals=json.dumps(signals, ensure_ascii=False),
        market=market,
        output=output,
        no_llm=False,
        debug=False,
    )

    try:
        await _reporter_cli.generate_report_cli(args)
        return {"success": True}
    except SystemExit as e:
        return {"error": f"Reporter exited with code {e.code}"}
    except Exception as e:
        return {"error": str(e)}


def print_summary(stats: Dict, hooks: Dict, reporter_result: Dict, date_utc: str, tz_name: str = "Asia/Taipei"):
    """輸出給 cron 的摘要"""
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone(timedelta(hours=8))  # fallback to UTC+8
    now = datetime.now(tz).strftime("%Y-%m-%d %H:%M %Z")

    print(f"=== AlphaEar Cron Pipeline === {now}")
    print(f"📊 Keyword scoring: {stats}")
    print(f"🔔 Hook triggered: {hooks['triggered']} ({hooks['count']} signals)")

    if hooks["triggered"]:
        for t in hooks["details"][:5]:
            print(f"   [{t['type']}] {t['score']:+.2f} | {t['title'][:60]}")

    print(f"📝 Reporter: {reporter_result}")

    # Top/Bottom 5（使用 pipeline 實際執行的 date_utc，而非昨天）
    news = fetch_today_news(date_utc)
    market_news = filter_market_news(news)
    market_news.sort(key=lambda x: x["sentiment_score"], reverse=True)

    if market_news:
        print("\n🔝 TOP 5:")
        for n in market_news[:5]:
            print(f"   {n['sentiment_score']:+.2f} [{n['source']}] {n['title'][:70]}")
        print("\n🔻 BOTTOM 5:")
        for n in market_news[-5:]:
            print(f"   {n['sentiment_score']:+.2f} [{n['source']}] {n['title'][:70]}")


async def main() -> int:
    parser = argparse.ArgumentParser(description="AlphaEar Cron Pipeline")
    parser.add_argument("--date", type=str, default=None, help="UTC date (YYYY-MM-DD), default today")
    parser.add_argument("--market", type=str, default="both", choices=["tw", "us", "both"])
    parser.add_argument("--output", type=str, default="markdown", choices=["markdown", "json", "line"])
    parser.add_argument("--skip-reporter", action="store_true", help="只做補分不觸發 Reporter")
    parser.add_argument("--hook-only", action="store_true", help="只檢查 Hook 不生成報告")
    parser.add_argument("--tz", type=str, default="Asia/Taipei", help="時區 (IANA 格式)，用於顯示與日誌時間戳記")
    args = parser.parse_args()

    date_utc = args.date or datetime.now(ZoneInfo(args.tz)).strftime("%Y-%m-%d")

    # 1. 關鍵字補分
    stats = run_keyword_scoring(date_utc)
    print(f"✅ Keyword scoring: {stats}")

    # 2. 取得今日新聞 + Hook 檢查
    news = fetch_today_news(date_utc)
    market_news = filter_market_news(news)
    hooks = check_hook_trigger(market_news)

    # 3. Reporter 觸發
    reporter_result = {"skipped": True}
    if not args.skip_reporter and hooks["triggered"] and not args.hook_only:
        signals = build_signals_for_reporter(market_news)
        print(f"🚀 Calling reporter with {len(signals)} signals...")
        reporter_result = await call_reporter_cli(signals, market=args.market, output=args.output)
    elif args.hook_only:
        reporter_result = {"mode": "hook-only"}

    # 4. 輸出摘要
    print_summary(stats, hooks, reporter_result, date_utc, tz_name=args.tz)

    # 回傳 exit code（避免在 async 函數內呼叫 sys.exit）
    return 1 if "error" in reporter_result else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
