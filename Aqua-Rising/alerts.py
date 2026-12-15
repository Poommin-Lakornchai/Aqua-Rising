"""แจ้งเตือนข่าวน้ำท่วมใหม่ในพื้นที่ (ส่งเข้า ALERT_WEBHOOK_URL ถ้าตั้งไว้)"""
import os

import pandas as pd
import requests
from sqlalchemy import text

from config import DATA
from db import engine

SENT = DATA / "alerted.txt"


def main():
    df = pd.read_sql(text("SELECT * FROM news WHERE predicted_flood = 1 AND is_target_area = '1'"), engine)
    sent = set(SENT.read_text().split()) if SENT.exists() else set()
    recent = pd.to_datetime(df["published"], errors="coerce", utc=True, format="mixed")
    df = df[recent >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=1)]
    for r in df.drop_duplicates("event_id").to_dict("records"):
        if r["event_id"] in sent:
            continue
        message = f"อาจมีน้ำท่วม (ผลจาก AI โปรดตรวจสอบ): {r['title']} {r['link']}"
        print(message)
        url = os.getenv("ALERT_WEBHOOK_URL")
        if url:
            requests.post(url, json={"text": message, "content": message}, timeout=30).raise_for_status()
        sent.add(r["event_id"])
    SENT.write_text("\n".join(sent))


if __name__ == "__main__":
    main()