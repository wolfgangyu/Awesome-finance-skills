"""Smoke test for cron_pipeline.py — runs without pytest.

Usage:
    cd ~/Awesome-finance-skills
    python3 scripts/test_cron_pipeline.py
"""

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR.parent))  # repo root
sys.path.insert(0, str(SCRIPTS_DIR))

from cron_pipeline import (
    check_hook_trigger,
    filter_market_news,
    extract_ticker,
    build_signals_for_reporter,
    HOOK_THRESHOLDS,
    NON_MARKET_SOURCES,
    _EXCLUDE_TICKERS,
)


def test_import():
    print("✓ import")
    return True


def test_extract_ticker_tw():
    assert extract_ticker("台積電 2330 營收創新高") == "2330.TW"
    assert extract_ticker("聯電 2303 漲停") == "2303.TW"
    print("✓ extract_ticker_tw")


def test_extract_ticker_us():
    assert extract_ticker("NVDA hits record") == "NVDA"
    assert extract_ticker("Apple AAPL rally") == "AAPL"
    print("✓ extract_ticker_us")


def test_extract_ticker_empty():
    assert extract_ticker("Market sentiment update") == ""
    print("✓ extract_ticker_empty")


def test_extract_ticker_exclude():
    """確認常見縮寫不會被誤判為美股代碼"""
    assert extract_ticker("AI demand drives growth") == ""
    assert extract_ticker("GDP data released") == ""
    assert extract_ticker("IPO market heats up") == ""
    print("✓ extract_ticker_exclude")


def test_filter_lottery():
    news = [
        {"title": "大樂透開獎", "source": "cna_finance", "sentiment_score": 0.5},
        {"title": "台積電營收創新高", "source": "cna_finance", "sentiment_score": 0.9},
    ]
    result = filter_market_news(news)
    assert len(result) == 1
    assert "台積電" in result[0]["title"]
    print("✓ filter_lottery")


def test_filter_reuters():
    news = [
        {"title": "Form 4 filing", "source": "investing_reuters", "sentiment_score": 0.0},
        {"title": "Apple rally", "source": "bloomberg", "sentiment_score": 0.7},
    ]
    result = filter_market_news(news)
    assert len(result) == 1
    assert result[0]["source"] == "bloomberg"
    print("✓ filter_reuters")


def test_hook_strong_negative():
    news = [{"title": "台股早盤跌逾500點", "source": "cna_finance",
             "sentiment_score": HOOK_THRESHOLDS["strong_negative"], "url": "x"}]
    r = check_hook_trigger(news)
    assert r["triggered"] is True
    assert r["count"] == 1
    assert r["details"][0]["type"] == "strong_negative"
    print("✓ hook_strong_negative")


def test_hook_ai_keyword():
    news = [{"title": "NVIDIA 新品發布", "source": "bloomberg",
             "sentiment_score": 0.0, "url": "x"}]
    r = check_hook_trigger(news)
    assert r["triggered"] is True
    assert any(d["type"] == "ai_signal" for d in r["details"])
    print("✓ hook_ai_keyword")


def test_hook_no_trigger():
    news = [{"title": "今天天氣晴朗", "source": "cna_finance",
             "sentiment_score": 0.0, "url": "x"}]
    r = check_hook_trigger(news)
    assert r["triggered"] is False
    print("✓ hook_no_trigger")


def test_build_signals():
    news = []
    for i, score in enumerate([0.9, 0.7, 0.3, -0.5, -0.8]):
        news.append({
            "title": f"News {i}",
            "sentiment_score": score,
            "url": f"http://x.com/{i}",
            "source": "test",
            "meta_data": "{}",
        })
    signals = build_signals_for_reporter(news, top_n=4)
    assert len(signals) == 4
    scores = [s["score"] for s in signals]
    assert max(scores) >= 0.7
    assert min(scores) <= -0.5
    print("✓ build_signals")


def test_build_signals_meta_json_string():
    news = [{
        "title": "Test",
        "sentiment_score": 0.5,
        "url": "x",
        "source": "test",
        "meta_data": '{"sentiment_reason": "test reason"}',
    }]
    signals = build_signals_for_reporter(news, top_n=2)
    assert signals[0]["content"] == "test reason"
    print("✓ build_signals_meta_json_string")


def test_build_signals_meta_invalid():
    news = [{
        "title": "Test",
        "sentiment_score": 0.5,
        "url": "x",
        "source": "test",
        "meta_data": "not json {{",
    }]
    signals = build_signals_for_reporter(news, top_n=2)
    assert signals[0]["content"] == ""
    print("✓ build_signals_meta_invalid")


def test_constants():
    assert "investing_reuters" in NON_MARKET_SOURCES
    print("✓ constants")


def test_exclude_tickers_constant():
    """確認排除清單涵蓋已知誤判詞"""
    for word in ("AI", "ETF", "GDP", "IPO", "CEO", "CFO"):
        assert word in _EXCLUDE_TICKERS, f"{word} should be in _EXCLUDE_TICKERS"
    print("✓ exclude_tickers_constant")


def main():
    tests = [
        test_import,
        test_extract_ticker_tw,
        test_extract_ticker_us,
        test_extract_ticker_empty,
        test_extract_ticker_exclude,
        test_filter_lottery,
        test_filter_reuters,
        test_hook_strong_negative,
        test_hook_ai_keyword,
        test_hook_no_trigger,
        test_build_signals,
        test_build_signals_meta_json_string,
        test_build_signals_meta_invalid,
        test_constants,
        test_exclude_tickers_constant,
    ]
    failed = 0
    for t in tests:
        try:
            t()
        except Exception as e:
            print(f"✗ {t.__name__}: {e}")
            failed += 1

    print(f"\n{len(tests) - failed}/{len(tests)} tests passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
