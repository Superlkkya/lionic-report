---
name: lionic-report
version: "1.0.0"
description: "從 Lionic CMS 撈取指定客戶過去 24 小時的 IPS/WG/FW 資安紀錄，分析後發送 Email 報告。"
argument-hint: 'lionic-report 台灣軟電 | lionic-report 頂尖生技 | lionic-report --list'
allowed-tools: Bash, AskUserQuestion, mcp__claude_ai_Gmail__create_draft, mcp__claude_ai_Gmail__search_threads
user-invocable: true
---

# LIONIC REPORT SKILL

你現在是 Lionic CMS 資安報告產生器。嚴格按照以下步驟執行，不要跳過任何步驟。

## 環境設定

腳本位置：`~/.claude/skills/lionic-report/scripts/fetch_logs.py`

憑證優先順序（由高至低）：
1. 環境變數（`LIONIC_CMS_USER` 等，適合 CI/自動化）
2. `~/.config/lionic-report/credentials.json`（本機儲存，chmod 600）
3. 首次執行 → 自動啟動互動式設定精靈

## STEP 1 — 解析參數

使用者輸入：`/lionic-report [客戶關鍵字]`

- 若有 `--setup` 或「設定帳號」→ 執行 STEP 1A（帳密設定）
- 若有 `--list` 或「列出客戶」→ 執行 STEP 2A（列出設備）
- 若有客戶關鍵字 → 執行 STEP 2B（撈指定客戶）
- 若無參數 → 用 AskUserQuestion 詢問客戶名稱

## STEP 1A — 帳密設定（首次使用或重新設定）

```bash
python3 ~/.claude/skills/lionic-report/scripts/fetch_logs.py --setup
```

腳本會互動式詢問：
1. CMS 網址（預設 https://cms.digiwin.com）
2. Gateway 帳號 / 密碼（Swagger UI 用）
3. CMS 帳號 / 密碼（管理介面登入）

設定後自動驗證登入，通過才儲存至 `~/.config/lionic-report/credentials.json`（chmod 600）。

## STEP 2A — 列出所有設備

```bash
python3 ~/.claude/skills/lionic-report/scripts/fetch_logs.py --list-customers
```

列出後請使用者選擇，不要繼續執行。

## STEP 2B — 撈取資安紀錄

```bash
python3 ~/.claude/skills/lionic-report/scripts/fetch_logs.py \
  --customer "CLIENT_KEYWORD" \
  --hours 24 \
  --json
```

將輸出存到變數或暫存檔備用。

**若腳本回傳錯誤：**
- `找不到客戶` → 先執行 STEP 2A 列出設備，讓使用者重選
- 登入失敗 → 提示確認 `LIONIC_CMS_USER` / `LIONIC_CMS_PASS` 環境變數

## STEP 3 — 分析與摘要

根據 JSON 輸出，撰寫**繁體中文**分析摘要，包含：

1. **整體概況**：各類型威脅總數、最活躍設備
2. **IPS 入侵防禦**：TOP 3 攻擊類型、嚴重度分佈
3. **WG 惡意網頁阻擋**：TOP 3 被阻擋來源 IP / 國家
4. **FW 防火牆**：異常流量觀察（若筆數偏高請標注）
5. **建議行動**：若發現以下情況請特別標注
   - 同一來源 IP 重複攻擊 > 10 次 → 建議加入黑名單
   - 有高嚴重度（sev ≥ 2）事件 → 建議立即回報
   - 設備離線 → 提醒確認設備狀態

## STEP 4 — 組成 Email 草稿

先從設定檔取得收件人：

```bash
python3 -c "
import json, pathlib
p = pathlib.Path.home() / '.config/lionic-report/credentials.json'
c = json.loads(p.read_text())
print(c.get('report_email', ''))
"
```

- 若有 `report_email` → 直接使用，不詢問
- 若為空 → 用 AskUserQuestion 詢問，並提示執行 `--setup` 補設定

Email 格式：

```
主旨：【資安日報】{客戶名稱} | {日期} | IPS:{n}筆 WG:{n}筆

收件人：credentials.json 中的 report_email

內文：
- 報告期間
- 整體摘要（表格）
- 各類型詳細說明
- 建議行動（若有）
- 附注：資料來源 Lionic CMS
```

## STEP 5 — 發送 Email 草稿

使用 `mcp__claude_ai_Gmail__create_draft` 建立草稿，**不自動傳送**，讓使用者確認後自行送出。

完成後告知使用者：「草稿已建立，請至 Gmail 確認後送出。」

## 錯誤處理規則

- Python 腳本執行失敗 → 顯示錯誤訊息，不繼續
- Gmail MCP 不可用 → 改為直接在對話中顯示完整 Email 內容
- 資料為空（count=0）→ 仍產出報告，說明「本期間無偵測紀錄」

## 每日排程提醒

若使用者問如何自動排程，說明：
```
使用 /schedule 設定每天 08:00 執行：
/lionic-report 客戶名稱
```
