"""Chạy trên GitHub Actions: lấy tin Gò Vấp và ghi data.json cho trang web."""
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import crawl_tro_govap as c

PHONE = re.compile(r"(?:\+?84|0)(?:[\s.\-]?\d){9}")

rows = {}
for offset in range(0, c.MAX_ADS, c.PAGE_SIZE):
    ads = c.fetch(offset)
    if ads is None or not ads:
        break
    for ad in ads:
        if c.in_go_vap(ad):
            r = c.to_row(ad)
            address = ", ".join(x for x in (r["duong"], r["phuong"], r["quan"]) if x)
            rows[ad.get("list_id")] = {
                "title": PHONE.sub("", r["tieu_de"]),
                "address": PHONE.sub("", address),
                "price": r["gia_vnd"] or 0,
                "size": r["dien_tich_m2"],
                "date": r["ngay_dang"],
                "link": r["link"],
            }
    time.sleep(c.DELAY)

if not rows:
    sys.exit("Không lấy được tin nào, giữ nguyên data.json cũ.")

updated = datetime.now(timezone(timedelta(hours=7))).strftime("%H:%M %d/%m/%Y")
with open("data.json", "w", encoding="utf-8") as f:
    json.dump({"updated": updated, "rooms": list(rows.values())}, f, ensure_ascii=False)
print(f"Đã ghi {len(rows)} tin")
