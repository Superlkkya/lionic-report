#!/usr/bin/env python3
"""
產生資安日報圖卡（PNG），適合夾進 Email 或分享 LINE 群組。
不依賴瀏覽器，純 Pillow + pilmoji 繪製，可在排程環境執行。

相依套件：pip install pillow pilmoji
字型需求：NotoSansTC-Regular.otf（中文）+ NotoColorEmoji.ttf（emoji）
          腳本會自動下載至 ~/.local/share/fonts/

用法：
  python3 generate_card.py --data report.json --output card.png
  或從 stdin：fetch_logs.py --json | generate_card.py --output card.png
"""

import json, os, sys, argparse, urllib.request
from PIL import Image, ImageDraw, ImageFont
from pilmoji import Pilmoji

# ── 字型路徑 ─────────────────────────────────────────────────────
FONT_DIR = os.path.expanduser("~/.local/share/fonts")
CJK_FONT_PATH   = os.path.join(FONT_DIR, "NotoSansTC-Regular.otf")
EMOJI_FONT_PATH = os.path.join(FONT_DIR, "NotoColorEmoji.ttf")

CJK_FONT_URL   = "https://github.com/googlefonts/noto-cjk/raw/main/Sans/SubsetOTF/TC/NotoSansTC-Regular.otf"
EMOJI_FONT_URL = "https://github.com/googlefonts/noto-emoji/raw/main/fonts/NotoColorEmoji.ttf"

def _ensure_fonts():
    os.makedirs(FONT_DIR, exist_ok=True)
    for path, url in [(CJK_FONT_PATH, CJK_FONT_URL), (EMOJI_FONT_PATH, EMOJI_FONT_URL)]:
        if not os.path.exists(path):
            print(f"下載字型：{os.path.basename(path)} ...", file=sys.stderr)
            urllib.request.urlretrieve(url, path)

def _font(size):
    if os.path.exists(CJK_FONT_PATH):
        return ImageFont.truetype(CJK_FONT_PATH, size)
    return ImageFont.load_default()

# ── 顏色 ─────────────────────────────────────────────────────────
C_BG      = "#F4F6F9"
C_HEADER  = "#1A3A5C"
C_WHITE   = "#FFFFFF"
C_GREY_BD = "#E2E8F0"
C_MUTED   = "#888888"
C_DARK    = "#2D3748"

CARDS = [
    ("IPS 入侵防禦", "ips",   "#FFF0F0", "#E53E3E"),
    ("WG 惡意網頁",  "wg",    "#FFFBF0", "#D69E2E"),
    ("FW 防火牆",    "fw",    "#F0F4FF", "#4A6CF7"),
    ("AV 防毒",      "av",    "#F0FFF4", "#38A169"),
    ("夜間事件",     "night", "#F5F0FF", "#805AD5"),
]

ALERT_BG = "#FFF5F5"
ALERT_BD = "#E53E3E"

# ── 尺寸（@1.5x 高解析度） ──────────────────────────────────────
W        = 1200
HEADER_H = 120
CARDS_H  = 165
SUMM_H   = 100   # 重點速覽
ALERT_H  = 57
FOOTER_H = 48
PAD      = 30
CARD_GAP = 12
RADIUS   = 12

def _tw(draw, text, font):
    bb = draw.textbbox((0, 0), text, font=font)
    return bb[2] - bb[0]

def _rounded_rect(draw, xy, r, fill):
    draw.rounded_rectangle(xy, radius=r, fill=fill)

def _truncate(text, font, draw, max_w):
    """若文字超寬則截斷加 …"""
    if _tw(draw, text, font) <= max_w:
        return text
    while text and _tw(draw, text + "…", font) > max_w:
        text = text[:-1]
    return text + "…"

def generate_card(data: dict, output_path: str) -> str:
    _ensure_fonts()

    customer = data["customers"][0]
    nick     = customer["nick"]
    date_str = data["period"]["end"][:10]

    counts = {
        "ips":   customer["IPS"]["count"],
        "wg":    customer["WG"]["count"],
        "fw":    customer["FW"]["count"],
        "av":    customer["AV"]["count"],
        "night": (customer["IPS"]["night"]["count"] +
                  customer["WG"]["night"]["count"] +
                  customer["FW"]["night"]["count"] +
                  customer["AV"]["night"]["count"]),
    }
    total = counts["ips"] + counts["wg"] + counts["fw"] + counts["av"]

    # ── 重點速覽資料 ──────────────────────────────────────────────
    # 主要攻擊手法（IPS top_msgs[0]）
    ips_top_msg = customer["IPS"]["top_msgs"][0] if customer["IPS"]["top_msgs"] else None
    # 主要病毒（AV top_msgs[0]）
    av_top_msg  = customer["AV"]["top_msgs"][0]  if customer["AV"]["top_msgs"]  else None
    # 最活躍外部攻擊 IP（IPS/WG top_src 中第一個非 192.168.* 的 IP）
    top_ext_ip = None
    for src_list in [customer["IPS"]["top_src"], customer["WG"]["top_src"]]:
        for ip, cnt in src_list:
            if not ip.startswith("192.168."):
                top_ext_ip = (ip, cnt)
                break
        if top_ext_ip:
            break

    # ── 警示邏輯 ───────────────────────────────────────────────
    alerts = []
    night_pct = round(counts["night"] / total * 100) if total else 0
    if night_pct > 40:
        alerts.append(f"⚠️ 夜間異常集中（{night_pct}%）— 建議啟用夜間自動封鎖")
    if customer["AV"]["count"] > 20:
        alerts.append(f"⚠️ 防毒警示集中（{customer['AV']['count']} 筆）— 建議立即檢查端點")
    if customer["AV"]["top_src"]:
        tip, tcnt = customer["AV"]["top_src"][0]
        if tcnt > 5 and tip.startswith("192.168."):
            alerts.append(f"🦠 內部感染風險：{tip}（{tcnt} 筆）— 建議立即隔離")
    for ip, cnt in customer["IPS"]["top_src"]:
        if cnt > 10:
            alerts.append(f"🔁 重複攻擊 IP：{ip}（{cnt} 次）— 建議加入黑名單")
            break

    H = HEADER_H + CARDS_H + SUMM_H + len(alerts) * ALERT_H + (PAD if alerts else 0) + FOOTER_H + PAD

    img  = Image.new("RGB", (W, H), C_BG)
    draw = ImageDraw.Draw(img)

    # ── Header ────────────────────────────────────────────────
    draw.rectangle([0, 0, W, HEADER_H], fill=C_HEADER)
    f_title  = _font(32)
    f_sub    = _font(20)
    online   = "🟢 線上" if customer["online"] else "🔴 離線"

    with Pilmoji(img) as pj:
        pj.text((PAD, 20), f"🛡️  資安日報 — {nick}", font=f_title, fill=C_WHITE,
                emoji_position_offset=(0, 3))
        pj.text((PAD, 72), f"報告日期：{date_str}   |   設備 IP：{customer['ip']}   |   {online}",
                font=f_sub, fill="#A8C4E0", emoji_position_offset=(0, 2))

    # ── 5 色卡 ────────────────────────────────────────────────
    card_w = (W - PAD * 2 - CARD_GAP * 4) // 5
    cy0    = HEADER_H + PAD // 2
    cy1    = cy0 + CARDS_H - PAD // 2
    f_label = _font(18)

    for i, (label, key, bg, accent) in enumerate(CARDS):
        x0 = PAD + i * (card_w + CARD_GAP)
        x1 = x0 + card_w
        _rounded_rect(draw, [x0, cy0, x1, cy1], RADIUS, bg)
        draw.rounded_rectangle([x0, cy0, x1, cy0 + 7], radius=3, fill=accent)

        num_str = f"{counts[key]:,}"
        fsize   = 36 if len(num_str) >= 6 else 42
        fn      = _font(fsize)
        cx      = x0 + card_w // 2
        nw      = _tw(draw, num_str, fn)
        draw.text((cx - nw // 2, cy0 + 24), num_str, font=fn, fill=accent)

        # 夜間卡額外顯示百分比
        if key == "night" and total > 0:
            pct_str = f"{night_pct}%"
            fp      = _font(20)
            pw      = _tw(draw, pct_str, fp)
            draw.text((cx - pw // 2, cy0 + 24 + fsize + 4), pct_str, font=fp, fill=accent)

        lw = _tw(draw, label, f_label)
        draw.text((cx - lw // 2, cy1 - 34), label, font=f_label, fill=C_MUTED)

    # ── 重點速覽 ──────────────────────────────────────────────
    sy0  = HEADER_H + CARDS_H + PAD // 2
    sy1  = sy0 + SUMM_H - PAD // 2
    sw   = (W - PAD * 2 - CARD_GAP * 2) // 3
    summ_items = [
        ("🔴 主要攻擊手法",
         ips_top_msg[0] if ips_top_msg else "—",
         f"{ips_top_msg[1]} 筆" if ips_top_msg else "",
         "#E53E3E"),
        ("🟢 主要病毒",
         av_top_msg[0]  if av_top_msg  else "（無偵測）",
         f"{av_top_msg[1]} 筆" if av_top_msg else "",
         "#38A169"),
        ("🌐 最活躍來源 IP",
         top_ext_ip[0] if top_ext_ip else "（無外部IP）",
         f"{top_ext_ip[1]} 次" if top_ext_ip else "",
         "#4A6CF7"),
    ]
    f_summ_title = _font(16)
    f_summ_main  = _font(18)
    f_summ_cnt   = _font(15)

    with Pilmoji(img) as pj:
        for i, (title, main, cnt, accent) in enumerate(summ_items):
            x0 = PAD + i * (sw + CARD_GAP)
            x1 = x0 + sw
            _rounded_rect(draw, [x0, sy0, x1, sy1], RADIUS, C_WHITE)
            draw.rectangle([x0, sy0, x0 + 4, sy1], fill=accent)

            pj.text((x0 + 14, sy0 + 8), title, font=f_summ_title, fill=C_MUTED,
                    emoji_position_offset=(0, 1))
            main_trunc = _truncate(main, f_summ_main, draw, sw - 20)
            draw.text((x0 + 14, sy0 + 32), main_trunc, font=f_summ_main, fill=C_DARK)
            if cnt:
                draw.text((x0 + 14, sy0 + 62), cnt, font=f_summ_cnt, fill=accent)

    # ── 警示列 ────────────────────────────────────────────────
    ay      = HEADER_H + CARDS_H + SUMM_H + PAD
    f_alert = _font(20)

    with Pilmoji(img) as pj:
        for alert_text in alerts:
            draw.rectangle([PAD, ay, W - PAD, ay + ALERT_H - 6], fill=ALERT_BG)
            draw.rectangle([PAD, ay, PAD + 6, ay + ALERT_H - 6], fill=ALERT_BD)
            pj.text((PAD + 18, ay + 13), alert_text, font=f_alert, fill="#C53030",
                    emoji_position_offset=(0, 2))
            ay += ALERT_H

    # ── Footer ────────────────────────────────────────────────
    f_footer = _font(17)
    fy = H - FOOTER_H + 12
    draw.line([PAD, fy - 12, W - PAD, fy - 12], fill=C_GREY_BD, width=1)
    draw.text((PAD, fy), "資料來源：Lionic CMS　|　自動產出", font=f_footer, fill=C_MUTED)
    dr = _tw(draw, date_str, f_footer)
    draw.text((W - PAD - dr, fy), date_str, font=f_footer, fill=C_MUTED)

    img.save(output_path, "PNG")
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data",   help="JSON 檔路徑")
    parser.add_argument("--output", default="/tmp/lionic_card.png")
    args = parser.parse_args()

    data = json.load(open(args.data)) if args.data else json.load(sys.stdin)
    out  = generate_card(data, args.output)
    print(f"圖卡已產出：{out}")
