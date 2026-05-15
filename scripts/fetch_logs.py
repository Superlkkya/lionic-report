#!/usr/bin/env python3
"""Lionic CMS 資安紀錄撈取腳本"""

import sys
import json
import time
import argparse
import subprocess
import tempfile
import os
import getpass
import stat
from datetime import datetime, timezone
from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "lionic-report" / "credentials.json"


# ── 憑證管理 ──────────────────────────────────────────────

def load_credentials():
    """從設定檔讀取憑證；若不存在則回傳 None。"""
    if not CONFIG_PATH.exists():
        return None
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except Exception:
        return None


def save_credentials(creds):
    """將憑證寫入設定檔，並設定 chmod 600。"""
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(creds, f, indent=2, ensure_ascii=False)
    CONFIG_PATH.chmod(stat.S_IRUSR | stat.S_IWUSR)  # 600
    print(f"\n✅ 憑證已儲存至 {CONFIG_PATH}")


def setup_wizard():
    """互動式憑證設定精靈。"""
    print("=" * 55)
    print("  Lionic CMS 初始設定")
    print("=" * 55)
    print("請依序輸入連線資訊（輸入後按 Enter）\n")

    cms_url = input("CMS 網址 [預設: https://cms.digiwin.com]: ").strip()
    if not cms_url:
        cms_url = "https://cms.digiwin.com"

    print("\n── Swagger UI 存取帳密（保護 API 文件頁面）──")
    gw_user = input("Gateway 帳號: ").strip()
    gw_pass = getpass.getpass("Gateway 密碼: ")

    print("\n── CMS 使用者帳密（登入 CMS 管理介面）──")
    cms_user = input("CMS 帳號: ").strip()
    cms_pass = getpass.getpass("CMS 密碼: ")

    print("\n── 報告寄送設定 ──")
    report_email = input("報告收件人 Email: ").strip()
    while not report_email or "@" not in report_email:
        print("  請輸入有效的 Email 地址")
        report_email = input("報告收件人 Email: ").strip()

    creds = {
        "cms_url": cms_url,
        "gateway_user": gw_user,
        "gateway_pass": gw_pass,
        "cms_user": cms_user,
        "cms_pass": cms_pass,
        "report_email": report_email,
    }

    print("\n正在驗證帳號...")
    if not test_login(creds):
        print("[ERROR] 登入失敗，請確認帳號密碼後重新執行 --setup", file=sys.stderr)
        sys.exit(1)

    save_credentials(creds)
    return creds


def test_login(creds):
    """嘗試登入 CMS，回傳 True/False。"""
    cookie_file = tempfile.mktemp(suffix=".txt")
    try:
        cmd = [
            "curl", "-sk", "--insecure",
            "-u", f"{creds['gateway_user']}:{creds['gateway_pass']}",
            "-X", "POST",
            "-H", "Content-Type: application/json",
            "-d", json.dumps({"data": {"id": creds["cms_user"], "password": creds["cms_pass"]}}),
            "-c", cookie_file,
            f"{creds['cms_url']}/apis/v1/sign_in",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        data = json.loads(result.stdout)
        if "error" in data:
            return False
        name = data.get("data", {}).get("name", "")
        print(f"✅ 登入成功！帳號：{data['data']['id']}（{name}）")
        return True
    except Exception:
        return False
    finally:
        if os.path.exists(cookie_file):
            os.remove(cookie_file)


def get_credentials(force_setup=False):
    """取得憑證：優先讀設定檔，否則執行設定精靈。"""
    # 環境變數最優先（CI/自動化情境）
    if os.environ.get("LIONIC_CMS_USER") and not force_setup:
        return {
            "cms_url": os.environ.get("LIONIC_CMS_URL", "https://cms.digiwin.com"),
            "gateway_user": os.environ.get("LIONIC_GATEWAY_USER", ""),
            "gateway_pass": os.environ.get("LIONIC_GATEWAY_PASS", ""),
            "cms_user": os.environ.get("LIONIC_CMS_USER", ""),
            "cms_pass": os.environ.get("LIONIC_CMS_PASS", ""),
            "report_email": os.environ.get("LIONIC_REPORT_EMAIL", ""),
        }

    if force_setup:
        return setup_wizard()

    creds = load_credentials()
    if creds is None:
        print("⚙️  尚未設定 Lionic CMS 帳號，啟動初始設定...\n")
        creds = setup_wizard()

    return creds


# ── API 呼叫 ──────────────────────────────────────────────

CREDS = {}  # 由 main() 注入


def curl(path, method="GET", data=None, cookie_file=None, xsrf=None, params=None):
    url = f"{CREDS['cms_url']}{path}"
    if params:
        query = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"{url}?{query}"

    cmd = [
        "curl", "-sk", "--insecure",
        "-u", f"{CREDS['gateway_user']}:{CREDS['gateway_pass']}",
        "-X", method,
        "-H", "Content-Type: application/json",
    ]
    if xsrf:
        cmd += ["-H", f"X-XSRF-TOKEN: {xsrf}"]
    if cookie_file:
        cmd += ["-b", cookie_file]
    if data:
        cmd += ["-d", json.dumps(data)]
    cmd.append(url)

    result = subprocess.run(cmd, capture_output=True, text=True)
    try:
        return json.loads(result.stdout)
    except Exception:
        print(f"[ERROR] API call failed: {result.stdout[:200]}", file=sys.stderr)
        return None


def sign_in(cookie_file):
    cmd = [
        "curl", "-sk", "--insecure",
        "-u", f"{CREDS['gateway_user']}:{CREDS['gateway_pass']}",
        "-X", "POST",
        "-H", "Content-Type: application/json",
        "-d", json.dumps({"data": {"id": CREDS["cms_user"], "password": CREDS["cms_pass"]}}),
        "-c", cookie_file,
        f"{CREDS['cms_url']}/apis/v1/sign_in",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    try:
        data = json.loads(result.stdout)
    except Exception:
        print("[ERROR] 無法解析登入回應", file=sys.stderr)
        sys.exit(1)

    if "error" in data:
        print(f"[ERROR] 登入失敗: {data['error']['msg']}", file=sys.stderr)
        print("請執行 --setup 重新設定帳號密碼", file=sys.stderr)
        sys.exit(1)

    xsrf = None
    with open(cookie_file) as f:
        for line in f:
            if "XSRF-TOKEN" in line:
                xsrf = line.strip().split("\t")[-1]
    return xsrf


def fetch_all_threats(cookie_file, xsrf, threat_type, start_ts, end_ts, box_id=None):
    """Fetch all threats with cursor pagination, using box-specific endpoint when bid is given."""
    results = []
    cursor = None
    path = f"/apis/v1/boxes/{box_id}/threats" if box_id else "/apis/v1/threats"
    while True:
        params = {
            "type": threat_type,
            "start": start_ts,
            "end": end_ts,
            "limit": 500,
        }
        if cursor:
            params["cursor"] = cursor

        resp = curl(path, cookie_file=cookie_file, xsrf=xsrf, params=params)
        if not resp or "data" not in resp:
            break
        results.extend(resp["data"])
        cursor = resp.get("meta", {}).get("next_cursor")
        if not cursor or len(resp["data"]) < 500:
            break
    return results


def is_nighttime(ts):
    """判斷 Unix timestamp 是否落在夜間（本地時間 21:00–05:00）。"""
    try:
        hour = datetime.fromtimestamp(int(ts)).hour
        return hour >= 21 or hour < 5
    except Exception:
        return False


def analyze_threats(threats, threat_type):
    if not threats:
        return {
            "count": 0, "top_src": [], "top_msgs": [], "blocked": 0, "logged": 0,
            "night": {"count": 0, "top_msgs": [], "top_src": []},
        }

    from collections import Counter
    src_counter = Counter()
    msg_counter = Counter()
    night_msg_counter = Counter()
    night_src_counter = Counter()
    blocked = 0
    logged = 0
    night_count = 0

    for t in threats:
        sip = t.get("sip", "unknown")
        msg = t.get("msg", "unknown")
        src_counter[sip] += 1
        msg_counter[msg] += 1
        if t.get("act") == "BLOCK":
            blocked += 1
        else:
            logged += 1

        # 夜間（21:00–05:00）獨立統計，優先用 ts 欄位，其次 time
        ts_val = t.get("ts") or t.get("time")
        if ts_val and is_nighttime(ts_val):
            night_count += 1
            night_msg_counter[msg] += 1
            night_src_counter[sip] += 1

    return {
        "count": len(threats),
        "blocked": blocked,
        "logged": logged,
        "top_src": src_counter.most_common(5),
        "top_msgs": msg_counter.most_common(5),
        "night": {
            "count": night_count,
            "top_msgs": night_msg_counter.most_common(3),
            "top_src": night_src_counter.most_common(3),
        },
    }


# ── 主程式 ────────────────────────────────────────────────

def main():
    global CREDS

    parser = argparse.ArgumentParser(description="Lionic CMS 資安紀錄撈取工具")
    parser.add_argument("--setup", action="store_true", help="重新設定 CMS 帳號密碼")
    parser.add_argument("--customer", help="客戶名稱（模糊比對設備 nick 欄位）")
    parser.add_argument("--list-customers", action="store_true", help="列出所有客戶設備")
    parser.add_argument("--hours", type=int, default=24, help="撈取過去幾小時（預設24）")
    parser.add_argument("--json", action="store_true", help="輸出 JSON 格式")
    args = parser.parse_args()

    CREDS = get_credentials(force_setup=args.setup)
    if args.setup:
        return  # 設定完成即結束

    cookie_file = tempfile.mktemp(suffix=".txt")
    try:
        xsrf = sign_in(cookie_file)

        boxes_resp = curl("/apis/v1/boxes", cookie_file=cookie_file, xsrf=xsrf)
        all_boxes = boxes_resp.get("data", []) if boxes_resp else []

        if args.list_customers:
            print("所有受管設備：")
            for b in all_boxes:
                status = "✅ 在線" if b.get("online") else "❌ 離線"
                print(f"  [{b['id']}] {b.get('nick','(無名稱)')} | {b.get('ip','')} | {status}")
            return

        if args.customer:
            keyword = args.customer.lower()
            target_boxes = [
                b for b in all_boxes
                if keyword in b.get("nick", "").lower() or keyword in b.get("name", "").lower()
            ]
            if not target_boxes:
                print(f"[ERROR] 找不到客戶：{args.customer}", file=sys.stderr)
                print("可用客戶：", [b.get("nick") for b in all_boxes], file=sys.stderr)
                sys.exit(1)
        else:
            target_boxes = all_boxes

        end_ts = int(time.time())
        start_ts = end_ts - (args.hours * 3600)
        start_dt = datetime.fromtimestamp(start_ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        end_dt = datetime.fromtimestamp(end_ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        report = {
            "period": {"start": start_dt, "end": end_dt, "hours": args.hours},
            "customers": [],
        }

        for box in target_boxes:
            bid = box["id"]
            nick = box.get("nick", box.get("name", bid))

            ips_threats = fetch_all_threats(cookie_file, xsrf, "IPS", start_ts, end_ts, bid)
            wg_threats = fetch_all_threats(cookie_file, xsrf, "WG", start_ts, end_ts, bid)
            fw_threats = fetch_all_threats(cookie_file, xsrf, "FW", start_ts, end_ts, bid)
            av_threats = fetch_all_threats(cookie_file, xsrf, "AV", start_ts, end_ts, bid)

            report["customers"].append({
                "id": bid,
                "nick": nick,
                "ip": box.get("ip"),
                "public_ip": box.get("public_ip"),
                "online": box.get("online"),
                "IPS": analyze_threats(ips_threats, "IPS"),
                "WG": analyze_threats(wg_threats, "WG"),
                "FW": analyze_threats(fw_threats, "FW"),
                "AV": analyze_threats(av_threats, "AV"),
            })

        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(f"\n{'='*60}")
            print(f"Lionic CMS 資安報告")
            print(f"時間區間：{start_dt} ~ {end_dt}")
            print(f"{'='*60}")

            for c in report["customers"]:
                status = "✅" if c["online"] else "❌"
                print(f"\n{status} 【{c['nick']}】 {c['ip']} / {c['public_ip']}")
                print(f"  ├─ IPS 入侵防禦：{c['IPS']['count']} 筆（阻擋 {c['IPS']['blocked']} / 記錄 {c['IPS']['logged']}）")
                for msg, cnt in c["IPS"]["top_msgs"][:3]:
                    print(f"  │    [{cnt}次] {msg[:60]}")
                print(f"  ├─ WG 惡意網頁：{c['WG']['count']} 筆（阻擋 {c['WG']['blocked']} / 記錄 {c['WG']['logged']}）")
                for ip, cnt in c["WG"]["top_src"][:3]:
                    print(f"  │    [{cnt}次] {ip}")
                print(f"  ├─ FW 防火牆：{c['FW']['count']} 筆")
                print(f"  └─ AV 防毒：{c['AV']['count']} 筆（阻擋 {c['AV']['blocked']} / 記錄 {c['AV']['logged']}）")
                for msg, cnt in c["AV"]["top_msgs"][:3]:
                    print(f"       [{cnt}次] {msg[:60]}")

    finally:
        if os.path.exists(cookie_file):
            os.remove(cookie_file)


if __name__ == "__main__":
    main()
