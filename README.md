# lionic-report

Claude Code Skill — 從 Lionic CMS 自動撈取資安紀錄、分析後發送 Email 日報。

## 功能

- 撈取指定客戶過去 24 小時的 **IPS 入侵防禦 / WG 惡意網頁 / FW 防火牆** 紀錄
- 自動分析 TOP 攻擊類型、來源 IP、阻擋統計
- 產出分析摘要並建立 Gmail 草稿（需 Gmail MCP）
- 支援多設備、多客戶管理

## 安裝

```bash
# 將 skill 複製到 Claude Code skills 目錄
cp -r lionic-report ~/.claude/skills/
```

## 初始設定（首次使用）

```bash
python3 ~/.claude/skills/lionic-report/scripts/fetch_logs.py --setup
```

依提示輸入：
1. CMS 網址
2. Gateway 帳號 / 密碼
3. CMS 帳號 / 密碼
4. 報告收件人 Email

設定完成後自動驗證並儲存至 `~/.config/lionic-report/credentials.json`（僅本人可讀，chmod 600）。

重新設定執行同一指令即可覆蓋。

## 使用方式（Claude Code 內）

```
/lionic-report 九寧          # 撈指定客戶 24h 報告
/lionic-report --list        # 列出所有受管設備
/lionic-report --setup       # 重新設定帳號密碼
```

## 自動化（CI / cron 環境）

若不想使用互動式設定，可改用環境變數（優先於設定檔）：

```bash
export LIONIC_CMS_URL=https://cms.digiwin.com
export LIONIC_GATEWAY_USER=your_gateway_user
export LIONIC_GATEWAY_PASS=your_gateway_pass
export LIONIC_CMS_USER=your_cms_user
export LIONIC_CMS_PASS=your_cms_pass
```

## 憑證儲存說明

| 方式 | 位置 | 適用情境 |
|------|------|----------|
| 設定檔 | `~/.config/lionic-report/credentials.json` | 個人主機日常使用 |
| 環境變數 | `LIONIC_CMS_USER` 等 | CI/自動排程 |

設定檔包含欄位：`cms_url`、`gateway_user`、`gateway_pass`、`cms_user`、`cms_pass`、`report_email`

> ⚠️ 請勿將 `credentials.json` 或含帳密的 `.env` 提交至 Git。`.gitignore` 已排除此檔案。

## 需求

- Python 3.8+
- `curl`
- Claude Code（執行 skill 用）
- Gmail MCP（發送草稿用，可選）

## 支援的 Lionic CMS API

- `POST /apis/v1/sign_in` — 登入取得 session
- `GET /apis/v1/boxes` — 列出設備
- `GET /apis/v1/boxes/{bid}/threats` — 設備威脅紀錄（分頁）
- `GET /apis/v1/boxes/{bid}/threats_count` — 設備威脅筆數
