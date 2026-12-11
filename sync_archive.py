"""
Module: sync_archive.py
Cong cu doc lap giup dong bo so lieu sang sheet luu tru ca nam 'data_daininh':
- Cot B, C, D: Muc nuoc thuong luu Htl (m) luc 07:00, 16:00, 24:00
- Cot E, F, G: Luu luong ve ho Qve (m3/s) luc 07:00, 16:00, 24:00

Cach dung:
1. Dong bo ngay hom nay:
   python sync_archive.py

2. Dong bo truc tiep tu sheet daininh sang data_daininh:
   python sync_archive.py --from-sheet

3. Dien bu so lieu trong qua khu (vi du tu 01/11/2026 den 07/11/2026):
   python sync_archive.py --start 01/11/2026 --end 07/11/2026
"""

import sys
import os
import argparse
from datetime import datetime

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from gsheet_sync import GoogleSheetSync, load_config
from crawler import DaiNinhCrawler

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(description="Dong bo so lieu sang sheet data_daininh (07h, 16h, 24h)")
    parser.add_argument("--date", type=str, default="", help="Ngay can dong bo (dd/mm/yyyy), mac dinh la ngay hom nay")
    parser.add_argument("--from-sheet", action="store_true", help="Doc truc tiep tu sheet daininh de sang data_daininh")
    parser.add_argument("--start", type=str, default="", help="Ngay bat dau dien bu (dd/mm/yyyy)")
    parser.add_argument("--end", type=str, default="", help="Ngay ket thuc dien bu (dd/mm/yyyy)")
    args = parser.parse_args()

    cfg = load_config()
    gsync = GoogleSheetSync(
        spreadsheet_id=cfg.get("spreadsheet_id"),
        sheet_name=cfg.get("sheet_name", "daininh"),
        archive_sheet_name=cfg.get("archive_sheet_name", "data_daininh")
    )
    crawler = DaiNinhCrawler(
        reservoir_id=cfg.get("reservoir_id", 45),
        reservoir_name=cfg.get("reservoir_name", "Đại Ninh")
    )

    if args.start and args.end:
        print(f"[*] Dang dien bu tu ngay {args.start} den ngay {args.end} sang sheet data_daininh...")
        cnt = gsync.backfill_archive_range(args.start, args.end, crawler)
        print(f"[OK] Hoan thanh dien bu: Da cap nhat {cnt} o du lieu sang sheet 'data_daininh'!")
        return

    if args.from_sheet:
        print("[*] Dang doc du lieu tu sheet 'daininh' de dong bo sang 'data_daininh'...")
        cnt = gsync.sync_daininh_sheet_to_archive()
        print(f"[OK] Da dong bo {cnt} o tu sheet 'daininh' sang 'data_daininh'!")
        return

    target_date = args.date.strip() or datetime.now().strftime("%d/%m/%Y")
    print(f"[*] Dang cao 3 moc gio (07:00, 16:00, 24:00) ngay {target_date}...")
    records = crawler.crawl_key_hours(target_date)
    print(f"[*] Lay duoc {len(records)} ban ghi tu EVN. Dang ghi sang 'data_daininh'...")
    cnt = gsync.sync_to_data_archive(records, target_date)
    print(f"[OK] Da cap nhat {cnt} o vao dong ngay {target_date} trong sheet 'data_daininh'!")


if __name__ == "__main__":
    main()
