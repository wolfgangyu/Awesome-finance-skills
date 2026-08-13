# Cron Schedule 部署範本

本文件提供一鍵部署指令，適用於 `wolfgangyu/Awesome-finance-skills` 的 `scripts/cron_pipeline.py` 生產環境。

---

## 前置條件

- 已安裝 Hermes Agent，並登入（`hermes auth`）
- 已 clone repo 到 `~/Awesome-finance-skills`
- `cron_pipeline.py` 可正常執行（測試：`python3 scripts/cron_pipeline.py --hook-only`）
- 4 支基礎 cron jobs 已存在（或準備建立）

---

## 取得現有 Job ID

```bash
hermes cron list | python3 -c "
import json, sys
for j in json.load(sys.stdin)['jobs']:
    print(f'{j[\"job_id\"]} | {j[\"name\"]}')
"
```

記下以下 4 支的 ID（需替換下方 `<..._ID>`）：

| 變數 | 對應 Job |
|---|---|
| `<US_NEWS_ID>` | alphaear-news US close |
| `<US_SENT_ID>` | alphaear-sentiment US close |
| `<TW_PRE_NEWS_ID>` | alphaear-news Taiwan pre-market |
| `<TW_PRE_SENT_ID>` | alphaear-sentiment Taiwan pre-market |

---

## 夏令時間部署 (3–11 月)

```bash
# 1. 美股收盤新聞 05:00
hermes cron edit <US_NEWS_ID> --schedule "0 5 * * 1-5"

# 2. 美股收盤情緒 05:15
hermes cron edit <US_SENT_ID> --schedule "15 5 * * 1-5"

# 3. 台股盤前新聞 07:30
hermes cron edit <TW_PRE_NEWS_ID> --schedule "30 7 * * 1-5"

# 4. 台股盤前情緒 07:45
hermes cron edit <TW_PRE_SENT_ID> --schedule "45 7 * * 1-5"

# 5. 台股收盤新聞 14:15（新增）
hermes cron create "15 14 * * 1-5" \
  "Run ~/cron-scripts/run_alphaear_news.sh then read the log tail and summarize what was fetched." \
  --name "alphaear-news Taiwan close" --deliver local

# 6. 台股收盤情緒 14:30（新增）
hermes cron create "30 14 * * 1-5" \
  "執行 python3 ~/Awesome-finance-skills/scripts/cron_pipeline.py --market tw" \
  --name "alphaear-sentiment Taiwan close" --deliver origin
```

---

## 冬令時間部署 (11–3 月)

```bash
# 1. 美股收盤新聞 06:00（順延 1 小時）
hermes cron edit <US_NEWS_ID> --schedule "0 6 * * 1-5"

# 2. 美股收盤情緒 06:15
hermes cron edit <US_SENT_ID> --schedule "15 6 * * 1-5"

# 3-4. 台股盤前不變（07:30 / 07:45）
# 5-6. 台股收盤不變（14:15 / 14:30）
```

---

## 驗證部署

```bash
# 列出所有 job 確認 schedule
hermes cron list | python3 -c "
import json, sys
for j in json.load(sys.stdin)['jobs']:
    if 'alphaear' in j['name'].lower():
        print(f'{j[\"schedule\"]} | {j[\"name\"]} | {j[\"next_run_at\"]}')"

# 手動觸發測試（不觸發 Reporter）
python3 ~/Awesome-finance-skills/scripts/cron_pipeline.py --hook-only --tz Asia/Taipei
```

---

## 回滾指令（如有誤）

```bash
# 刪除新增的收盤兩支 job
hermes cron delete <TW_CLOSE_NEWS_ID>
hermes cron delete <TW_CLOSE_SENT_ID>

# 恢復原排程（夏令 -> 06:00/06:15 或冬令 -> 05:00/05:15）
hermes cron edit <US_NEWS_ID> --schedule "0 6 * * 1-5"
hermes cron edit <US_SENT_ID> --schedule "15 6 * * 1-5"
```

---

## 相關檔案

- `scripts/cron_pipeline.py` — 主 pipeline（支援 `--tz` 參數）
- `scripts/CRON_USAGE.md` — 完整使用說明與排程表
- `scripts/test_cron_pipeline.py` — 15 項 smoke test