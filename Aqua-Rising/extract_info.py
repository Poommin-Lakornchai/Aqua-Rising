"""ดึงสถานที่/ระดับน้ำ/สถานะ ด้วยรายชื่อสถานที่ + regex (ไม่พบ = None ไม่เดา)"""
import re

import pandas as pd

from config import DATA, LABELED, LOCATIONS

GAZ = DATA / "gazetteer.csv"
DEFAULT_GAZ = """location,subdistrict,district,province
หาดบางแสน,แสนสุข,เมืองชลบุรี,ชลบุรี
ตลาดหนองมน,แสนสุข,เมืองชลบุรี,ชลบุรี
เขาสามมุข,แสนสุข,เมืองชลบุรี,ชลบุรี
หาดวอนนภา,แสนสุข,เมืองชลบุรี,ชลบุรี
บางแสน,แสนสุข,เมืองชลบุรี,ชลบุรี
"""


def water_level_cm(text):
    pattern = (r"(?:ระดับน้ำ|น้ำท่วม|ท่วมสูง|น้ำสูง)[^0-9]{0,30}?"
               r"(\d+(?:\.\d+)?)(?:\s*[-–]\s*(\d+(?:\.\d+)?))?\s*(เซนติเมตร|ซม\.|เมตร)")
    m = re.search(pattern, text)
    if not m:
        return None
    value = float(m.group(2) or m.group(1))  # ช่วง 30-50 ใช้ค่าสูงสุด
    return value * 100 if m.group(3) == "เมตร" else value


def flood_status(text):
    if re.search(r"คลี่คลาย|น้ำลด|เข้าสู่ภาวะปกติ", text):
        return "receded"
    if re.search(r"น้ำท่วม|ท่วมขัง|น้ำรอระบาย", text):
        return "ongoing"
    return "not_reported"


def severity(text, level):
    if re.search(r"สัญจรไม่ได้|ไม่สามารถสัญจร|ตัดขาด", text):
        return "high"
    if re.search(r"รถเล็ก[^ ]{0,15}(ลำบาก|ผ่านไม่ได้)", text) or (level or 0) >= 30:
        return "medium"
    if re.search(r"ท่วมขัง|น้ำรอระบาย", text):
        return "low"
    return "not_reported"


def find_locations(text, gaz):
    found = []
    for row in gaz.sort_values("location", key=lambda s: s.str.len(), ascending=False).to_dict("records"):
        name = row["location"]
        if name in text:
            found.append(row)
            text = text.replace(name, " ")
    return found


def extract(text, gaz):
    level = water_level_cm(text)
    return {"flood_status": flood_status(text), "severity": severity(text, level),
            "water_level_cm": level, "locations": find_locations(text, gaz)}


def load_gazetteer():
    if not GAZ.exists():
        GAZ.write_text(DEFAULT_GAZ, encoding="utf-8")
    return pd.read_csv(GAZ)


def main():
    gaz, rows = load_gazetteer(), []
    df = pd.read_csv(LABELED, dtype=str).fillna("")
    for r in df[df["is_flood"].str.startswith("1")].to_dict("records"):
        info = extract(f"{r['title']} {r['summary']} {r['content']}", gaz)
        for loc in info["locations"]:
            # ระดับน้ำผูกกับสถานที่ได้แน่นอนเมื่อข่าวมีสถานที่เดียว
            level = info["water_level_cm"] if len(info["locations"]) == 1 else None
            rows.append({"news_id": r["news_id"], **loc, "water_level_cm": level})
    cols = ["news_id", "location", "subdistrict", "district", "province", "water_level_cm"]
    pd.DataFrame(rows, columns=cols).to_csv(LOCATIONS, index=False, encoding="utf-8-sig")
    print(f"{len(rows)} สถานที่ -> {LOCATIONS}")


if __name__ == "__main__":
    main()