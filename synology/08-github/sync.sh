#!/bin/bash
# ============================================================
# 同步並執行資安分析腳本
# 排程建議：Synology 工作排程器，每週一 08:00
# 執行位置：/volume1/DSC/99-cowork/AI-BRAIN/08-github/
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CREDS="$SCRIPT_DIR/credentials.json"
REPO_DIR="$SCRIPT_DIR/repo"
LOG_DIR="$SCRIPT_DIR/logs"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
LOG_FILE="$LOG_DIR/sync_$TIMESTAMP.log"

# ── 參數（可由排程器覆寫）──────────────────────────────────
CUSTOMER="${1:-瑞眾}"
HOURS="${2:-168}"

exec > >(tee -a "$LOG_FILE") 2>&1
echo "======================================================"
echo " Lionic 資安分析  $(date '+%Y-%m-%d %H:%M:%S')"
echo " 客戶：$CUSTOMER  |  時間範圍：近 ${HOURS}h"
echo "======================================================"

# ── 前置檢查 ──────────────────────────────────────────────
if [ ! -f "$CREDS" ]; then
    echo "[ERROR] 找不到憑證檔：$CREDS"
    echo "請先執行 setup.sh 並填入帳密"
    exit 1
fi

# ── Step 1：從 GitHub 拉取最新腳本（僅腳本，不含帳密）─────
echo ""
echo "[1/4] 更新腳本..."
if [ -d "$REPO_DIR/.git" ]; then
    git -C "$REPO_DIR" pull origin main --quiet && echo "  ✅ 腳本已是最新版本"
else
    echo "  ⚠️  repo 不存在，請先執行 setup.sh"
    exit 1
fi

# ── Step 2：載入憑證為環境變數（不寫入任何 git 追蹤檔案）──
echo ""
echo "[2/4] 載入憑證（本地，不上傳）..."
export LIONIC_CMS_URL=$(python3 -c "import json; d=json.load(open('$CREDS')); print(d.get('cms_url','https://cms.digiwin.com'))")
export LIONIC_GATEWAY_USER=$(python3 -c "import json; d=json.load(open('$CREDS')); print(d.get('gateway_user',''))")
export LIONIC_GATEWAY_PASS=$(python3 -c "import json; d=json.load(open('$CREDS')); print(d.get('gateway_pass',''))")
export LIONIC_CMS_USER=$(python3 -c "import json; d=json.load(open('$CREDS')); print(d.get('cms_user',''))")
export LIONIC_CMS_PASS=$(python3 -c "import json; d=json.load(open('$CREDS')); print(d.get('cms_pass',''))")
export LIONIC_REPORT_EMAIL=$(python3 -c "import json; d=json.load(open('$CREDS')); print(d.get('report_email',''))")
TELEGRAM_TOKEN=$(python3 -c "import json; d=json.load(open('$CREDS')); print(d.get('telegram_bot_token',''))")
TELEGRAM_CHAT=$(python3 -c "import json; d=json.load(open('$CREDS')); print(d.get('telegram_chat_id',''))")
echo "  ✅ 憑證載入完成（帳密僅存於本機 $CREDS）"

# ── Step 3：撈取資安紀錄 ──────────────────────────────────
echo ""
echo "[3/4] 撈取 ${CUSTOMER} 資安紀錄..."
REPORT_JSON="$LOG_DIR/report_${CUSTOMER}_$TIMESTAMP.json"
LATEST_JSON="$LOG_DIR/latest_report.json"

python3 "$REPO_DIR/scripts/fetch_logs.py" \
    --customer "$CUSTOMER" \
    --hours "$HOURS" \
    --json > "$REPORT_JSON"

if [ $? -ne 0 ] || [ ! -s "$REPORT_JSON" ]; then
    echo "  [ERROR] 撈取失敗，請確認帳密與網路連線"
    exit 1
fi

cp "$REPORT_JSON" "$LATEST_JSON"
echo "  ✅ 資料已存至：$REPORT_JSON"

# ── Step 4：產生圖卡與摘要 ────────────────────────────────
echo ""
echo "[4/4] 產生分析報告..."
CARD_PNG="$LOG_DIR/card_${CUSTOMER}_$TIMESTAMP.png"
LATEST_PNG="$LOG_DIR/latest_card.png"
SUMMARY_MD="$LOG_DIR/summary_${CUSTOMER}_$TIMESTAMP.md"
LATEST_MD="$LOG_DIR/latest_summary.md"

python3 "$REPO_DIR/scripts/generate_card.py" \
    --data "$REPORT_JSON" \
    --output "$CARD_PNG" && {
    cp "$CARD_PNG" "$LATEST_PNG"
    echo "  ✅ 圖卡：$CARD_PNG"
} || echo "  ⚠️  圖卡產生失敗（繼續執行）"

python3 "$REPO_DIR/scripts/summarize_report.py" "$REPORT_JSON" > "$SUMMARY_MD"
cp "$SUMMARY_MD" "$LATEST_MD"
echo "  ✅ 摘要：$SUMMARY_MD"

# ── Telegram 通知（選填）─────────────────────────────────
if [ -n "$TELEGRAM_TOKEN" ] && [ -n "$TELEGRAM_CHAT" ]; then
    echo ""
    echo "[+] 傳送 Telegram 通知..."
    CAPTION=$(python3 -c "
import json
d = json.load(open('$REPORT_JSON'))
c = d['customers'][0]
nick = c['nick']
date_str = d['period']['end'][:10]
total = c['IPS']['count'] + c['WG']['count'] + c['FW']['count'] + c['AV']['count']
night = (c['IPS']['night']['count'] + c['WG']['night']['count'] +
         c['FW']['night']['count'] + c['AV']['night']['count'])
pct = round(night/total*100) if total else 0
print(f'🛡️ 資安週報 — {nick}\n📅 {date_str}\nIPS: {c[\"IPS\"][\"count\"]}  WG: {c[\"WG\"][\"count\"]}  FW: {c[\"FW\"][\"count\"]:,}  AV: {c[\"AV\"][\"count\"]}\n🌙 夜間: {night:,} 筆（{pct}%）')
")
    if [ -f "$CARD_PNG" ]; then
        curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_TOKEN}/sendPhoto" \
            -F "chat_id=${TELEGRAM_CHAT}" \
            -F "photo=@${CARD_PNG}" \
            -F "caption=${CAPTION}" > /dev/null && echo "  ✅ Telegram 圖卡傳送成功"
    else
        curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_TOKEN}/sendMessage" \
            -d "chat_id=${TELEGRAM_CHAT}" \
            -d "text=${CAPTION}" > /dev/null && echo "  ✅ Telegram 文字通知傳送成功"
    fi
fi

# ── 清理舊日誌（保留 30 天）──────────────────────────────
find "$LOG_DIR" -name "*.json" -mtime +30 -delete
find "$LOG_DIR" -name "*.png"  -mtime +30 -delete
find "$LOG_DIR" -name "*.md"   -mtime +30 -delete
find "$LOG_DIR" -name "sync_*.log" -mtime +30 -delete

echo ""
echo "======================================================"
echo " 完成！結果存於：$LOG_DIR"
echo " 最新報告：$LATEST_MD"
echo "======================================================"
