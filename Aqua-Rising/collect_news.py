import hashlib
from datetime import datetime, timezone
from urllib.parse import quote

import feedparser
import pandas as pd
import requests

from config import KEYWORDS, RAW


def collect():
    rows = []
    now = datetime.now(timezone.utc).isoformat()
    for kw in KEYWORDS:
        url = f"https://news.google.com/rss/search?q={quote(kw)}&hl=th&gl=TH&ceid=TH:th"
        try:
            res = requests.get(url, timeout=30)
            res.raise_for_status()
        except requests.RequestException as e:
            print(f"ข้าม {kw}: {e}")
            continue
        for e in feedparser.parse(res.content).entries:
            link = e.get("link", "")
            rows.append({
                "news_id": hashlib.sha1(link.encode()).hexdigest()[:12],
                "title": e.get("title", ""),
                "published": e.get("published", ""),
                "source": e.get("source", {}).get("title", ""),
                "link": link,
                "summary": e.get("summary", ""),
                "keyword": kw,
                "fetched_at": now,
            })
    new = pd.DataFrame(rows)
    if RAW.exists():
        new = pd.concat([pd.read_csv(RAW), new])
    if new.empty:
        print("ไม่ได้ข่าว")
        return
    new.drop_duplicates("link").to_csv(RAW, index=False, encoding="utf-8-sig")
    print(f"ข่าวดิบทั้งหมด {new['link'].nunique()} รายการ -> {RAW}")


if __name__ == "__main__":
    collect()