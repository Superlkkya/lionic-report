---
name: lionic-report
version: "1.0.0"
description: "從 Lionic CMS 撈取指定客戶過去 24 小時的 IPS/WG/FW/AV 資安紀錄，分析後發送 Email 報告。"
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

將輸出**同時存到暫存檔**，後續步驟共用：

```bash
python3 ~/.claude/skills/lionic-report/scripts/fetch_logs.py \
  --customer "CLIENT_KEYWORD" \
  --hours 24 \
  --json > /tmp/lionic_report_data.json
```

**若腳本回傳錯誤：**
- `找不到客戶` → 先執行 STEP 2A 列出設備，讓使用者重選
- 登入失敗 → 提示確認 `LIONIC_CMS_USER` / `LIONIC_CMS_PASS` 環境變數

## STEP 2C — 產生圖卡

資料撈完後，**立刻**產圖卡（1200px 高解析度 PNG）：

```bash
python3 ~/.claude/skills/lionic-report/scripts/generate_card.py \
  --data /tmp/lionic_report_data.json \
  --output /tmp/lionic_card.png
```

圖卡包含：5 色數據卡、重點速覽（主要攻擊手法 / 主要病毒 / 最活躍來源 IP）、警示列。

**若 generate_card.py 失敗**（缺字型、缺套件）→ 記錄錯誤但**繼續執行**，略過 STEP 2D（Telegram 傳圖）。

## STEP 2D — 傳送圖卡至 Telegram

圖卡產生成功後，立刻透過 Telegram Bot API 傳圖給用戶：

```bash
python3 -c "
import json, pathlib, subprocess, sys

# 讀取 token
env_file = pathlib.Path.home() / '.claude/channels/telegram/.env'
token = ''
for line in env_file.read_text().splitlines():
    if line.startswith('TELEGRAM_BOT_TOKEN='):
        token = line.split('=', 1)[1].strip()

# 讀取 chat_id（取 allowFrom 第一個）
access = json.loads((pathlib.Path.home() / '.claude/channels/telegram/access.json').read_text())
chat_id = access.get('allowFrom', [''])[0]

if not token or not chat_id:
    print('Telegram 設定不齊，跳過傳圖', file=sys.stderr)
    sys.exit(0)

# 讀取客戶名稱與日期
data = json.loads(pathlib.Path('/tmp/lionic_report_data.json').read_text())
nick = data['customers'][0]['nick']
date_str = data['period']['end'][:10]
c = data['customers'][0]
total = c['IPS']['count'] + c['WG']['count'] + c['FW']['count'] + c['AV']['count']
night = (c['IPS']['night']['count'] + c['WG']['night']['count'] +
         c['FW']['night']['count'] + c['AV']['night']['count'])
night_pct = round(night / total * 100) if total else 0

caption = (
    f'🛡️ 資安日報 — {nick}\n'
    f'📅 {date_str}\n'
    f'IPS: {c[\"IPS\"][\"count\"]}  WG: {c[\"WG\"][\"count\"]}  '
    f'FW: {c[\"FW\"][\"count\"]:,}  AV: {c[\"AV\"][\"count\"]}\n'
    f'🌙 夜間事件：{night:,} 筆（{night_pct}%）'
)

result = subprocess.run([
    'curl', '-s', '-X', 'POST',
    f'https://api.telegram.org/bot{token}/sendPhoto',
    '-F', f'chat_id={chat_id}',
    '-F', 'photo=@/tmp/lionic_card.png',
    '-F', f'caption={caption}'
], capture_output=True, text=True)

import json as _json
resp = _json.loads(result.stdout)
if resp.get('ok'):
    print('Telegram 圖卡傳送成功')
else:
    print(f'Telegram 傳送失敗：{resp}', file=sys.stderr)
"
```

**失敗處理：**
- token 或 chat_id 不存在 → 靜默略過，繼續後續步驟
- curl 錯誤 → 顯示警告，繼續建立 Email 草稿

## STEP 3 — 分析與摘要

根據 JSON 輸出，撰寫**繁體中文**分析摘要，包含：

1. **整體概況**：各類型威脅總數、最活躍設備
2. **IPS 入侵防禦**：TOP 3 攻擊類型、嚴重度分佈
3. **WG 惡意網頁阻擋**：TOP 3 被阻擋來源 IP / 國家
4. **FW 防火牆**：異常流量觀察（若筆數偏高請標注）
5. **AV 防毒系統**：
   - 偵測總數、阻擋 vs 記錄比例
   - TOP 3 病毒 / 惡意程式名稱（msg 欄位）
   - 來源 IP 集中度（若同一 IP > 5 次，標注「內部感染風險」）
   - 若 AV 事件 > 20 筆 → ⚠️ 標注「防毒警示集中」並加入建議行動
   - 若 count=0 → 說明「本期間無防毒偵測紀錄」（正常無需警示）
6. **🌙 夜間異常分析（21:00–05:00）**：
   - 統計夜間（本地時間晚上 9 點到隔天早上 5 點）各類型事件數
   - 列出夜間 TOP 3 攻擊手法與來源 IP
   - 計算夜間佔全日比例，若夜間比例 > 40% 請以 ⚠️ 標注「夜間異常集中」
   - 若夜間 IPS 事件 > 50 筆，視為高風險，加入建議行動
6. **建議行動**：若發現以下情況請特別標注
   - 同一來源 IP 重複攻擊 > 10 次 → 建議加入黑名單
   - 有高嚴重度（sev ≥ 2）事件 → 建議立即回報
   - 設備離線 → 提醒確認設備狀態
   - 夜間攻擊比例 > 40% → 建議設置夜間強化監控或自動封鎖規則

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

Email 格式（HTML）：

**主旨：**
```
【資安日報】{客戶名稱} | {YYYY-MM-DD} | IPS:{n}筆 WG:{n}筆 AV:{n}筆（夜間:{n}筆）
```

**內文使用以下 HTML 模板**（全部 inline style，相容 Gmail），將 `{變數}` 替換為實際資料：

> ⚠️ Gmail 會剝除 `<style>` 區塊，所有樣式必須 inline，卡片排版必須用 `<table>` 而非 flex/grid。

```html
<!DOCTYPE html>
<html lang="zh-TW">
<head><meta charset="UTF-8"></head>
<body style="font-family:'Segoe UI',Arial,sans-serif;background:#f4f6f9;margin:0;padding:20px;color:#333;">
<table width="100%" cellpadding="0" cellspacing="0" style="max-width:680px;margin:0 auto;">
<tr><td>

  <!-- 外框 -->
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#fff;border-radius:8px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,.1);">
  <tr><td>

    <!-- HEADER -->
    <table width="100%" cellpadding="0" cellspacing="0">
    <tr><td style="background:linear-gradient(135deg,#1a3a5c,#2d6a9f);padding:24px 28px;">
      <div style="color:#fff;font-size:20px;font-weight:700;margin:0 0 4px;">🛡️ 資安日報 — {客戶名稱}</div>
      <div style="color:rgba(255,255,255,.85);font-size:13px;">報告期間：{開始時間} ～ {結束時間} &nbsp;|&nbsp; 設備 IP：{設備IP} &nbsp;|&nbsp; 狀態：{線上狀態}</div>
    </td></tr>
    </table>

    <!-- SUMMARY CARDS（5 格 table） -->
    <table width="100%" cellpadding="0" cellspacing="0" style="background:#f8fafc;padding:16px 20px;">
    <tr>
      <td width="20%" style="padding:4px;">
        <table width="100%" cellpadding="12" cellspacing="0" style="background:#fff0f0;border-radius:8px;border-top:4px solid #e53e3e;text-align:center;">
        <tr><td><div style="font-size:26px;font-weight:700;color:#e53e3e;line-height:1.1;">{IPS_COUNT}</div><div style="font-size:11px;color:#666;margin-top:4px;">🔴 IPS 入侵防禦</div></td></tr>
        </table>
      </td>
      <td width="20%" style="padding:4px;">
        <table width="100%" cellpadding="12" cellspacing="0" style="background:#fffbf0;border-radius:8px;border-top:4px solid #d69e2e;text-align:center;">
        <tr><td><div style="font-size:26px;font-weight:700;color:#d69e2e;line-height:1.1;">{WG_COUNT}</div><div style="font-size:11px;color:#666;margin-top:4px;">🟡 WG 惡意網頁</div></td></tr>
        </table>
      </td>
      <td width="20%" style="padding:4px;">
        <table width="100%" cellpadding="12" cellspacing="0" style="background:#f0f4ff;border-radius:8px;border-top:4px solid #4a6cf7;text-align:center;">
        <tr><td><div style="font-size:26px;font-weight:700;color:#4a6cf7;line-height:1.1;">{FW_COUNT}</div><div style="font-size:11px;color:#666;margin-top:4px;">🔵 FW 防火牆</div></td></tr>
        </table>
      </td>
      <td width="20%" style="padding:4px;">
        <table width="100%" cellpadding="12" cellspacing="0" style="background:#f0fff4;border-radius:8px;border-top:4px solid #38a169;text-align:center;">
        <tr><td><div style="font-size:26px;font-weight:700;color:#38a169;line-height:1.1;">{AV_COUNT}</div><div style="font-size:11px;color:#666;margin-top:4px;">🟢 AV 防毒</div></td></tr>
        </table>
      </td>
      <td width="20%" style="padding:4px;">
        <table width="100%" cellpadding="12" cellspacing="0" style="background:#f5f0ff;border-radius:8px;border-top:4px solid #805ad5;text-align:center;">
        <tr><td><div style="font-size:26px;font-weight:700;color:#805ad5;line-height:1.1;">{NIGHT_COUNT}</div><div style="font-size:11px;color:#666;margin-top:4px;">🌙 夜間事件</div></td></tr>
        </table>
      </td>
    </tr>
    </table>

    <!-- 警示區（有才輸出，條件見模板填充規則） -->
    <table width="100%" cellpadding="0" cellspacing="0">
    <tr><td style="padding:12px 28px 4px;">
      {IF_NIGHT_ALERT}<table width="100%" cellpadding="10" cellspacing="0" style="background:#fff5f5;border-left:4px solid #e53e3e;border-radius:4px;margin-bottom:8px;font-size:13px;"><tr><td>⚠️ <strong>夜間異常集中（{NIGHT_PCT}%）</strong> — 建議設置夜間強化監控或自動封鎖規則</td></tr></table>{/IF_NIGHT_ALERT}
      {IF_AV_ALERT}<table width="100%" cellpadding="10" cellspacing="0" style="background:#fff5f5;border-left:4px solid #e53e3e;border-radius:4px;margin-bottom:8px;font-size:13px;"><tr><td>⚠️ <strong>防毒警示集中（{AV_COUNT} 筆）</strong> — 建議立即檢查端點防護狀態</td></tr></table>{/IF_AV_ALERT}
      {IF_IP_ALERT}<table width="100%" cellpadding="10" cellspacing="0" style="background:#fff8e1;border-left:4px solid #f59e0b;border-radius:4px;margin-bottom:8px;font-size:13px;"><tr><td>🔁 <strong>重複攻擊 IP：{REPEAT_IP}（{REPEAT_COUNT} 次）</strong> — 建議加入黑名單</td></tr></table>{/IF_IP_ALERT}
      {IF_SEV_ALERT}<table width="100%" cellpadding="10" cellspacing="0" style="background:#fff5f5;border-left:4px solid #e53e3e;border-radius:4px;margin-bottom:8px;font-size:13px;"><tr><td>🚨 <strong>高嚴重度事件（sev≥2）偵測到 {HIGH_SEV_COUNT} 筆</strong> — 建議立即回報</td></tr></table>{/IF_SEV_ALERT}
      {IF_INTERNAL_IP_ALERT}<table width="100%" cellpadding="10" cellspacing="0" style="background:#fff5f5;border-left:4px solid #e53e3e;border-radius:4px;margin-bottom:8px;font-size:13px;"><tr><td>🦠 <strong>內部感染風險：{INTERNAL_IP}（{INTERNAL_COUNT} 次）</strong> — 高度懷疑端點感染，建議立即隔離並全面掃描</td></tr></table>{/IF_INTERNAL_IP_ALERT}
    </td></tr>
    </table>

    <!-- IPS -->
    <table width="100%" cellpadding="0" cellspacing="0" style="border-top:1px solid #eee;">
    <tr><td style="padding:16px 28px;">
      <div style="font-size:15px;font-weight:700;color:#1a3a5c;margin-bottom:12px;">🔴 IPS 入侵防禦 — {IPS_COUNT} 筆（封鎖 {IPS_BLOCKED} / 記錄 {IPS_LOGGED}）</div>
      <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:13px;">
        <tr><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">攻擊類型</th><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">次數</th><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">嚴重度</th></tr>
        {IPS_ROWS}
        <!-- 列格式：
        <tr><td style="padding:8px 10px;border-bottom:1px solid #f0f0f0;">SQL Injection</td><td style="padding:8px 10px;border-bottom:1px solid #f0f0f0;">83</td><td style="padding:8px 10px;border-bottom:1px solid #f0f0f0;"><span style="display:inline-block;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600;background:#fed7d7;color:#c53030;">HIGH</span></td></tr>
        badge 顏色：HIGH=background:#fed7d7;color:#c53030 / MED=background:#fefcbf;color:#975a16 / LOW=background:#c6f6d5;color:#276749
        -->
      </table>
      <div style="font-size:12px;color:#888;margin-top:8px;">主要來源 IP：{IPS_TOP_SRC}</div>
    </td></tr>
    </table>

    <!-- WG -->
    <table width="100%" cellpadding="0" cellspacing="0" style="border-top:1px solid #eee;">
    <tr><td style="padding:16px 28px;">
      <div style="font-size:15px;font-weight:700;color:#1a3a5c;margin-bottom:12px;">🟡 WG 惡意網頁阻擋 — {WG_COUNT} 筆（全數封鎖）</div>
      <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:13px;">
        <tr><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">來源 IP</th><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">國家</th><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">次數</th></tr>
        {WG_ROWS}
      </table>
      <div style="font-size:12px;color:#888;margin-top:8px;">夜間佔比：{WG_NIGHT_COUNT} / {WG_COUNT} = {WG_NIGHT_PCT}%</div>
    </td></tr>
    </table>

    <!-- FW -->
    <table width="100%" cellpadding="0" cellspacing="0" style="border-top:1px solid #eee;">
    <tr><td style="padding:16px 28px;">
      <div style="font-size:15px;font-weight:700;color:#1a3a5c;margin-bottom:8px;">🔵 FW 防火牆 — {FW_COUNT} 筆</div>
      {IF_FW_HIGH}<div style="color:#e53e3e;font-size:13px;margin-bottom:8px;">⚠️ 流量筆數偏高，請確認是否有異常連線行為</div>{/IF_FW_HIGH}
      <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:13px;">
        <tr><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">內部來源 IP（流量最多）</th><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">次數</th></tr>
        {FW_ROWS}
      </table>
      <div style="font-size:12px;color:#888;margin-top:8px;">夜間佔比：{FW_NIGHT_COUNT} / {FW_COUNT} = {FW_NIGHT_PCT}%</div>
    </td></tr>
    </table>

    <!-- AV -->
    <table width="100%" cellpadding="0" cellspacing="0" style="border-top:1px solid #eee;">
    <tr><td style="padding:16px 28px;">
      <div style="font-size:15px;font-weight:700;color:#1a3a5c;margin-bottom:8px;">🟢 AV 防毒系統 — {AV_COUNT} 筆（封鎖 {AV_BLOCKED} / 記錄 {AV_LOGGED}）</div>
      {IF_AV_DATA}
      {IF_INTERNAL_AV}<div style="color:#e53e3e;font-size:13px;margin-bottom:8px;">⚠️ 所有 AV 事件來源集中於內部 IP：{INTERNAL_AV_IP}，高度懷疑端點感染</div>{/IF_INTERNAL_AV}
      <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:13px;">
        <tr><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">病毒 / 惡意程式</th><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">來源 IP</th><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">處置</th><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">次數</th></tr>
        {AV_ROWS}
      </table>
      {/IF_AV_DATA}
      {IF_NO_AV}<div style="font-size:13px;color:#38a169;">✅ 本期間無防毒偵測紀錄</div>{/IF_NO_AV}
    </td></tr>
    </table>

    <!-- 夜間分析 -->
    <table width="100%" cellpadding="0" cellspacing="0" style="border-top:1px solid #eee;">
    <tr><td style="padding:16px 28px;">
      <div style="font-size:15px;font-weight:700;color:#1a3a5c;margin-bottom:8px;">🌙 夜間異常分析（21:00–05:00）</div>
      <div style="font-size:13px;margin-bottom:10px;">夜間事件：{NIGHT_COUNT} 筆，佔全日 <strong style="color:#805ad5;">{NIGHT_PCT}%</strong></div>
      <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:13px;">
        <tr><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">攻擊手法</th><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">來源 IP</th><th style="background:#f0f4f8;text-align:left;padding:8px 10px;color:#555;">次數</th></tr>
        {NIGHT_ROWS}
      </table>
    </td></tr>
    </table>

    <!-- 建議行動（有才顯示） -->
    {IF_RECOMMENDATIONS}
    <table width="100%" cellpadding="0" cellspacing="0" style="border-top:1px solid #eee;">
    <tr><td style="padding:16px 28px;">
      <div style="font-size:15px;font-weight:700;color:#1a3a5c;margin-bottom:8px;">📋 建議行動</div>
      <ul style="font-size:13px;padding-left:18px;margin:0;line-height:2.2;">
        {RECOMMENDATION_ITEMS}
      </ul>
    </td></tr>
    </table>
    {/IF_RECOMMENDATIONS}

    <!-- FOOTER -->
    <table width="100%" cellpadding="0" cellspacing="0" style="border-top:1px solid #eee;">
    <tr><td style="background:#f8fafc;padding:14px 28px;font-size:11px;color:#999;text-align:center;">
      資料來源：Lionic CMS &nbsp;|&nbsp; 自動產出，如有疑問請聯繫資安團隊
    </td></tr>
    </table>

  </td></tr>
  </table>

</td></tr>
</table>
</body></html>
```

**模板填充規則：**
- `{IF_XXX}...{/IF_XXX}` 區塊：條件成立才輸出，否則整段刪除
- `{XXX_ROWS}` 展開為對應的 `<tr>` HTML 列，td 必須帶 inline style（見各區塊註解）
- badge 嚴重度 inline style：HIGH=`background:#fed7d7;color:#c53030` / MED=`background:#fefcbf;color:#975a16` / LOW=`background:#c6f6d5;color:#276749`
- `{RECOMMENDATION_ITEMS}` 展開為 `<li>` 清單項目
- 禁止使用 `class=`，Gmail 會剝除所有 class-based 樣式

## STEP 5 — 發送 Email 草稿（含圖卡附件）

讀取圖卡 base64，呼叫 `mcp__claude_ai_Gmail__create_draft`：

```python
# 讀取 base64
import pathlib
b64 = pathlib.Path('/tmp/lionic_card_b64.txt').read_text().strip()
date_str = "{YYYY-MM-DD}"   # 從 data["period"]["end"][:10] 取得
filename = f"lionic_card_{date_str}.png"
```

呼叫時傳入 `attachments` 欄位：

```
attachments: [
  {
    "content": "<b64 內容>",
    "filename": "lionic_card_YYYY-MM-DD.png",
    "mimeType": "image/png",
    "inline": false
  }
]
```

**注意：** Gmail MCP 目前不支援附件，草稿不含圖卡。圖卡已透過 STEP 2D 傳送至 Telegram。

草稿建立後**不自動傳送**，讓使用者確認後自行送出。

完成後告知使用者：「✅ 完成！Gmail 草稿已建立（請確認後送出）。圖卡已傳送至 Telegram，也存於 /tmp/lionic_card.png 可直接分享 LINE。」

## 錯誤處理規則

- Python 腳本執行失敗 → 顯示錯誤訊息，不繼續
- 圖卡產生失敗 → 記錄警告，繼續建立 Email（不夾附件）
- Gmail MCP 不可用 → 改為直接在對話中顯示完整 Email 內容
- 資料為空（count=0）→ 仍產出報告，說明「本期間無偵測紀錄」

## 每日排程提醒

若使用者問如何自動排程，說明：
```
使用 /schedule 設定每天 08:00 執行：
/lionic-report 客戶名稱
```
