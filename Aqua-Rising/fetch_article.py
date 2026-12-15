"""ดึงเนื้อหาจากเว็บต้นทาง (ตรวจเงื่อนไขการใช้งานของแต่ละเว็บก่อน)"""
import sys
import time

import pandas as pd
import trafilatura
from googlenewsdecoder import gnewsdecoder

from config import RAW


def get_content(link):
    try:
        decoded = gnewsdecoder(link)
        url = decoded["decoded_url"] if decoded.get("status") else link
        page = trafilatura.fetch_url(url)
        return (trafilatura.extract(page) or "") if page else ""
    except Exception as e:
        print("ดึงไม่สำเร็จ:", e)
        return ""


def main(limit=20):
    df = pd.read_csv(RAW)
    if "content" not in df:
        df["content"] = ""
    df["content"] = df["content"].fillna("").astype(str)
    if "tried" not in df:
        df["tried"] = 0
    df["tried"] = df["tried"].fillna(0)
    # ข่าวที่เคยลองแล้วไม่สำเร็จจะไม่ถูกลองซ้ำ
    todo = df.index[(df["content"] == "") & (df["tried"] == 0)][:limit]
    for i in todo:
        df.at[i, "content"] = get_content(df.at[i, "link"])
        df.at[i, "tried"] = 1
        print(len(df.at[i, "content"]), df.at[i, "title"][:60])
        time.sleep(2)
    df.to_csv(RAW, index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 20)