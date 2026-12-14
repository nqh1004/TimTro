"""Gom tin cho thuê phòng trọ ở Gò Vấp từ API công khai của Chợ Tốt / Nhà Tốt.

Chạy:  python crawl_tro_govap.py
Ra:    phongtro_govap.csv (mở được bằng Excel). Chỉ cần Python 3, không cài thêm gì.
"""
import csv
import json
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime

API = "https://gateway.chotot.com/v1/public/ad-listing"
PAGE_SIZE = 50
MAX_ADS = 10000          # giới hạn số tin API cho lật trang
DELAY = 1.0              # nghỉ giữa các request, tránh bị chặn
OUTPUT = "phongtro_govap.csv"

# Phường mới của khu Gò Vấp (sau sáp nhập 2025)
WARDS = ["Hạnh Thông", "An Nhơn", "Gò Vấp", "An Hội Đông",
         "Thông Tây Hội", "An Hội Tây"]


def norm(text):
    return unicodedata.normalize("NFC", str(text or "")).strip().lower()


def in_go_vap(ad):
    location = [norm(v) for k, v in ad.items()
                if k.startswith(("area_name", "ward_name")) or k == "address"]
    if any("gò vấp" in v for v in location):
        return True
    wards = {norm(w) for w in WARDS}
    return any(v.removeprefix("phường ") in wards for v in location)


def fetch(offset):
    query = urllib.parse.urlencode({
        "cg": 1050,            # phòng trọ
        "region_v2": 13000,    # TP.HCM
        "st": "u",             # tin cho thuê
        "limit": PAGE_SIZE,
        "o": offset,
    })
    req = urllib.request.Request(f"{API}?{query}",
                                 headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as res:
                return json.load(res).get("ads", [])
        except (OSError, ValueError) as err:
            print(f"Lỗi ở offset {offset}: {err} (lần {attempt + 1})")
            time.sleep(3 * (attempt + 1))
    return None


def to_row(ad):
    ts = ad.get("list_time")
    return {
        "tieu_de": ad.get("subject", ""),
        "gia_vnd": ad.get("price", ""),
        "dien_tich_m2": ad.get("size", ""),
        "phuong": ad.get("ward_name", ""),
        "quan": ad.get("area_name", ""),
        "duong": ad.get("street_name", ""),
        "nguoi_dang": ad.get("account_name", ""),
        "ngay_dang": datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d %H:%M") if ts else "",
        "mo_ta": ad.get("body", ""),
        "link": f"https://www.nhatot.com/{ad.get('list_id')}.htm",
    }


def safe_cell(value):
    # Tránh Excel hiểu nội dung tin đăng là công thức
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def main():
    rows = {}
    for offset in range(0, MAX_ADS, PAGE_SIZE):
        ads = fetch(offset)
        if ads is None:
            print("Dừng sớm vì lỗi mạng hoặc bị chặn.")
            break
        if not ads:
            break
        for ad in ads:
            if in_go_vap(ad):
                rows[ad.get("list_id")] = to_row(ad)
        print(f"Đã quét {offset + len(ads)} tin, khớp Gò Vấp: {len(rows)}")
        time.sleep(DELAY)

    if not rows:
        print("Không có tin nào. Có thể API đã đổi, hãy kiểm tra lại.")
        return
    ordered = sorted(rows.values(), key=lambda r: r["ngay_dang"], reverse=True)
    with open(OUTPUT, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(ordered[0]))
        writer.writeheader()
        writer.writerows({k: safe_cell(v) for k, v in r.items()} for r in ordered)
    print(f"Xong: {len(ordered)} tin -> {OUTPUT}")


if __name__ == "__main__":
    main()
