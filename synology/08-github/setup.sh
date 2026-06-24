#!/bin/bash
# ============================================================
# 一次性初始化腳本 — 在 Synology 上執行一次即可
# 執行位置：/volume1/DSC/99-cowork/AI-BRAIN/08-github/
# ============================================================

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== Lionic Report — Synology 初始化 ==="

# 1. 確認 Python3 與必要套件
echo "[1/4] 檢查 Python 環境..."
python3 -m pip install --user pillow pilmoji 2>/dev/null || {
    echo "  ⚠️  pip 安裝失敗，請先在 Synology 套件中心安裝 Python3"
    exit 1
}
echo "  ✅ Python 套件就緒"

# 2. Clone 腳本 repo（僅取 scripts/ 目錄，不含敏感設定）
echo "[2/4] 下載最新腳本..."
REPO_DIR="$SCRIPT_DIR/repo"
GITHUB_REPO="https://github.com/superlkkya/lionic-report.git"

if [ -d "$REPO_DIR/.git" ]; then
    git -C "$REPO_DIR" pull origin main
    echo "  ✅ 腳本已更新"
else
    git clone --depth 1 "$GITHUB_REPO" "$REPO_DIR"
    echo "  ✅ 腳本下載完成"
fi

# 3. 建立憑證檔（若不存在）
echo "[3/4] 初始化憑證檔..."
CREDS="$SCRIPT_DIR/credentials.json"
if [ ! -f "$CREDS" ]; then
    cp "$SCRIPT_DIR/credentials.template.json" "$CREDS"
    chmod 600 "$CREDS"
    echo "  ⚠️  已建立 credentials.json，請編輯填入實際帳密："
    echo "      $CREDS"
else
    echo "  ✅ 憑證檔已存在"
fi

# 4. 建立 logs 目錄
mkdir -p "$SCRIPT_DIR/logs"
echo "[4/4] 目錄結構就緒"

echo ""
echo "=== 初始化完成 ==="
echo "下一步：編輯帳密 → nano $CREDS"
echo "執行分析 → bash $SCRIPT_DIR/sync.sh"
