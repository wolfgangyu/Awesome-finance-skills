# Cron Pipeline 使用指南

## 為什麼需要這個？

直接從 cron job 呼叫 alphaear-reporter 會遇到以下陷阱：

1. **檔名混淆** — `report_cli.py` 才是真正的 CLI entry point，不是 `reporter.py`
2. **Hyphen 套件問題** — `alphaear-reporter` 目錄名帶 hyphen，Python import 不合法
3. **Relative import 失敗** — cron 環境沒有套件上下文
4. **缺 `--signals` 參數** — Reporter CLI 必須接收 JSON 格式的 signals，不能直接傳日期/市場

`scripts/cron_pipeline.py` 把這些全部隔離 — cron job 只需要呼叫一個入口。

## 取代舊的 prompt 流程

**Before**（每個 cron job 都內嵌 ~70 行 prompt）：
```bash
python3 ~/Awesome-finance-skills/skills/alphaear-reporter/scripts/report_cli.py --market both --days 1
# ↑ 一定失敗：檔名錯、參數錯、沒有 signals
```

**After**：
```bash
python3 ~/Awesome-finance-skills/scripts/cron_pipeline.py --market both
```

## 完整流程

1. **關鍵字批次打分** — 呼叫 alphaear-sentiment 的 KeywordScorer
2. **過濾非市場新聞** — 排除彩券、政治、社會新聞
3. **Hook 條件判斷** — 強正/負面、 AI/半導體關鍵字
4. **建構 Reporter signals** — 取 top/bottom 各 5，自動提取 ticker
5. **呼叫 Reporter CLI** — 透過 wrapper 隔離所有 import / path 陷阱
6. **輸出摘要** — Top/Bottom 5、Hook 觸發、Reporter 結果

## 參數

| 參數 | 預設 | 說明 |
|---|---|---|
| `--date` | 今天 UTC | 起始日期 (YYYY-MM-DD) |
| `--market` | `both` | tw / us / both |
| `--output` | `markdown` | markdown / json / line |
| `--skip-reporter` | false | 只補分不觸發 Reporter |
| `--hook-only` | false | 只檢查 Hook 條件（仍會執行關鍵字補分） |

## Hook 觸發條件

| 條件 | 閾值 |
|---|---|
| 強正面（利多） | score ≥ +0.6 |
| 強負面（暴跌） | score ≤ -0.6 |
| AI / 半導體訊號 | 標題含 nvidia, 輝達, 台積電, ai, 半導體, 晶片 |

## 輸出範例

```
=== AlphaEar Cron Pipeline === 2026-08-11 23:59 UTC+8
📊 Keyword scoring: {'scored': 12, 'total_unscored': 12}
🔔 Hook triggered: True (29 signals)
   [strong_positive] +1.00 | 巨有科技第2季賺贏去年全年　每股純益2.59元創新高
   [ai_signal] +1.00 | AI相關需求提振經濟　新加坡大幅上修今年成長預測
🚀 Calling reporter with 10 signals...
# 研究報告
## 未命名主題
...
```

## 取代 4 個 cron job 的 prompt

把每個 cron job 的 prompt 從 70 行縮短成 1 行：

```
執行 `python3 ~/Awesome-finance-skills/scripts/cron_pipeline.py --market {tw|us|both}`
```

或加上 `--skip-reporter`（純情緒分析）。

---

## 建議生產排程（台股為主）

> **關鍵**：台股開盤前需反映美股隔夜行情。美股收盤時間隨夏/冬令不同：
> - **夏令 (3–11 月)**：美股收盤 **04:00** 台北時間
> - **冬令 (11–3 月)**：美股收盤 **05:00** 台北時間

### 夏令時間排程表

| 台北時間 | Job | 用途 |
|---|---|---|
| **05:00** | `alphaear-news US close` | 美股收盤新聞抓取 |
| **05:15** | `alphaear-sentiment US close` | 美收盤情緒分析 → 給 07:45 台盤前參考 |
| **07:30** | `alphaear-news Taiwan pre-market` | 台股開盤前新聞（含美股隔夜、歐股、期貨） |
| **07:45** | `alphaear-sentiment Taiwan pre-market` | **盤前情緒報告**（含美股隔夜影響、期貨缺口、重大新聞） |
| **14:15** | `alphaear-news Taiwan close` | 收盤後新聞抓取（13:30 收盤、新聞約 14:00–14:30 齊發） |
| **14:30** | `alphaear-sentiment Taiwan close` | **收盤情緒報告**（盤中題材、外資買賣超、法人動向） |

### 冬令時間排程表

| 台北時間 | Job | 用途 |
|---|---|---|
| **06:00** | `alphaear-news US close` | 美股收盤新聞抓取（順延 1 小時） |
| **06:15** | `alphaear-sentiment US close` | 美收盤情緒分析 |
| **07:30** | `alphaear-news Taiwan pre-market` | 不變（台股開盤固定 09:00） |
| **07:45** | `alphaear-sentiment Taiwan pre-market` | 不變 |
| **14:15** | `alphaear-news Taiwan close` | 不變 |
| **14:30** | `alphaear-sentiment Taiwan close` | 不變 |

### 快速部署指令（夏令）

```bash
# 美股收盤
hermes cron edit <US_NEWS_ID>  --schedule "0 5 * * 1-5"
hermes cron edit <US_SENT_ID>  --schedule "15 5 * * 1-5"

# 台股盤前
hermes cron edit <TW_PRE_NEWS_ID>  --schedule "30 7 * * 1-5"
hermes cron edit <TW_PRE_SENT_ID>  --schedule "45 7 * * 1-5"

# 台股收盤（新增兩支）
hermes cron create "15 14 * * 1-5" "Run ~/cron-scripts/run_alphaear_news.sh then read the log tail and summarize what was fetched." --name "alphaear-news Taiwan close" --deliver local
hermes cron create "30 14 * * 1-5" "執行 python3 ~/Awesome-finance-skills/scripts/cron_pipeline.py --market tw" --name "alphaear-sentiment Taiwan close" --deliver origin
```

> ⚠️ 夏/冬令切換需手動執行上述 `hermes cron edit --schedule`。`cron_pipeline.py` 支援 `--tz` 參數自訂時區（預設 `Asia/Taipei`）。
