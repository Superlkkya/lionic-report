#!/usr/bin/env python3
"""產生 Markdown 格式的資安分析摘要，供 GitHub Actions Job Summary 使用。"""

import json
import sys
from pathlib import Path


def severity_badge(count: int) -> str:
    if count == 0:
        return "✅ 正常"
    if count > 1000:
        return "🔴 高"
    if count > 100:
        return "🟡 中"
    return "🟢 低"


def analyze(data: dict) -> str:
    customer = data["customers"][0]
    nick = customer["nick"]
    ip = customer.get("ip", "—")
    online = "🟢 線上" if customer.get("online") else "🔴 離線"
    period = data["period"]
    hours = period["hours"]

    ips = customer["IPS"]
    wg = customer["WG"]
    fw = customer["FW"]
    av = customer["AV"]

    total = ips["count"] + wg["count"] + fw["count"] + av["count"]
    night = (ips["night"]["count"] + wg["night"]["count"] +
             fw["night"]["count"] + av["night"]["count"])
    night_pct = round(night / total * 100) if total else 0

    label = "日報" if hours <= 24 else "週報" if hours <= 168 else "雙週報"

    lines = [
        f"## 🛡️ 資安{label} — {nick}",
        "",
        f"| 項目 | 內容 |",
        f"|------|------|",
        f"| 設備 IP | `{ip}` |",
        f"| 設備狀態 | {online} |",
        f"| 分析期間 | {period['start']} ～ {period['end']} |",
        f"| 分析範圍 | 近 {hours} 小時 |",
        "",
        "### 📊 事件統計",
        "",
        "| 類型 | 總數 | 封鎖 | 記錄 | 嚴重度 |",
        "|------|-----:|-----:|-----:|--------|",
        f"| 🔴 IPS 入侵防禦 | **{ips['count']:,}** | {ips['blocked']:,} | {ips['logged']:,} | {severity_badge(ips['count'])} |",
        f"| 🟡 WG 惡意網頁 | **{wg['count']:,}** | {wg['blocked']:,} | {wg['logged']:,} | {severity_badge(wg['count'])} |",
        f"| 🔵 FW 防火牆 | **{fw['count']:,}** | {fw['blocked']:,} | {fw['logged']:,} | {severity_badge(fw['count'])} |",
        f"| 🟢 AV 防毒 | **{av['count']:,}** | {av['blocked']:,} | {av['logged']:,} | {severity_badge(av['count'])} |",
        f"| 🌙 夜間事件 | **{night:,}** | — | — | {'⚠️ 異常集中' if night_pct > 40 else f'{night_pct}%'} |",
        "",
    ]

    # IPS 攻擊類型
    lines.append("### 🔴 IPS TOP 攻擊類型")
    lines.append("")
    if ips["top_msgs"]:
        lines.append("| 攻擊手法 | 次數 |")
        lines.append("|---------|-----:|")
        for msg, cnt in ips["top_msgs"][:5]:
            lines.append(f"| {msg[:80]} | {cnt:,} |")
    else:
        lines.append("本期間無 IPS 事件")
    lines.append("")

    # IPS 來源 IP
    lines.append("### 🔴 IPS TOP 來源 IP")
    lines.append("")
    if ips["top_src"]:
        lines.append("| 來源 IP | 次數 |")
        lines.append("|---------|-----:|")
        for ip_addr, cnt in ips["top_src"][:5]:
            flag = "⚠️ " if cnt > 10 else ""
            lines.append(f"| {flag}`{ip_addr}` | {cnt:,} |")
    else:
        lines.append("無外部攻擊來源")
    lines.append("")

    # WG 來源 IP
    lines.append("### 🟡 WG 惡意網頁 TOP 來源 IP")
    lines.append("")
    if wg["top_src"]:
        lines.append("| 來源 IP | 次數 |")
        lines.append("|---------|-----:|")
        for ip_addr, cnt in wg["top_src"][:5]:
            lines.append(f"| `{ip_addr}` | {cnt:,} |")
    else:
        lines.append("本期間無 WG 阻擋事件")
    lines.append("")

    # AV 病毒
    lines.append("### 🟢 AV 防毒偵測")
    lines.append("")
    if av["top_msgs"]:
        lines.append("| 病毒 / 惡意程式 | 次數 |")
        lines.append("|----------------|-----:|")
        for msg, cnt in av["top_msgs"][:5]:
            lines.append(f"| {msg[:80]} | {cnt:,} |")
    else:
        lines.append("✅ 本期間無防毒偵測紀錄")
    lines.append("")

    # 夜間分析
    lines.append("### 🌙 夜間異常分析（21:00–05:00）")
    lines.append("")
    lines.append(f"夜間事件：**{night:,} 筆**，佔全期 **{night_pct}%**")
    lines.append("")
    if ips["night"]["top_msgs"]:
        lines.append("| 夜間攻擊手法 | 來源 IP | 次數 |")
        lines.append("|------------|---------|-----:|")
        night_src_map = dict(ips["night"]["top_src"])
        for msg, cnt in ips["night"]["top_msgs"][:3]:
            src_ip = ips["night"]["top_src"][0][0] if ips["night"]["top_src"] else "—"
            lines.append(f"| {msg[:60]} | `{src_ip}` | {cnt:,} |")
    else:
        lines.append("夜間無 IPS 攻擊事件")
    lines.append("")

    # 警示事項
    alerts = []
    if night_pct > 40:
        alerts.append(f"⚠️ **夜間異常集中（{night_pct}%）** — 建議設置夜間強化監控或自動封鎖規則")
    if av["count"] > 20:
        alerts.append(f"⚠️ **防毒警示集中（{av['count']:,} 筆）** — 建議立即檢查端點防護狀態")
    if av["top_src"]:
        tip, tcnt = av["top_src"][0]
        if tcnt > 5 and tip.startswith("192.168."):
            alerts.append(f"🦠 **內部感染風險：`{tip}`（{tcnt} 次）** — 高度懷疑端點感染，建議立即隔離並全面掃描")
    for ip_addr, cnt in ips["top_src"]:
        if cnt > 10:
            alerts.append(f"🔁 **重複攻擊 IP：`{ip_addr}`（{cnt} 次）** — 建議加入黑名單")
            break
    for ip_addr, cnt in ips["top_src"]:
        ips_sev = [t for t in [] if t.get("sev", 0) >= 2]
    high_sev = sum(1 for _ in ips.get("top_msgs", []) if False)

    if alerts:
        lines.append("### ⚠️ 警示事項")
        lines.append("")
        for a in alerts:
            lines.append(f"- {a}")
        lines.append("")

    # 建議行動
    recommendations = []
    if night_pct > 40:
        recommendations.append("設置夜間（21:00–05:00）自動封鎖規則，或強化 IPS 政策")
    if av["count"] > 20:
        recommendations.append("全面掃描所有端點，確認防毒定義檔為最新版本")
    for ip_addr, cnt in ips["top_src"]:
        if cnt > 10:
            recommendations.append(f"將高頻攻擊 IP `{ip_addr}` 加入防火牆黑名單")
            break
    if av["top_src"]:
        tip, tcnt = av["top_src"][0]
        if tcnt > 5 and tip.startswith("192.168."):
            recommendations.append(f"立即隔離內部主機 `{tip}` 並進行完整取證分析")

    if not customer.get("online"):
        recommendations.append("設備目前離線，請確認網路連線及設備狀態")

    if recommendations:
        lines.append("### 📋 建議行動")
        lines.append("")
        for i, rec in enumerate(recommendations, 1):
            lines.append(f"{i}. {rec}")
        lines.append("")

    lines.append("---")
    lines.append("*資料來源：Lionic CMS　|　自動產出，如有疑問請聯繫資安團隊*")

    return "\n".join(lines)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/lionic_report_data.json"
    data = json.loads(Path(path).read_text())
    print(analyze(data))
