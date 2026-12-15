"""แปลงชื่อสถานที่เป็นพิกัดด้วย Nominatim (ไม่เกิน 1 ครั้ง/วินาที ควรตรวจพิกัดด้วยคน)"""
import time

import pandas as pd
import requests

from config import DATA, LOCATIONS

CACHE = DATA / "geocode_cache.csv"


def lookup(query):
    res = requests.get("https://nominatim.openstreetmap.org/search",
                       params={"q": query, "format": "json", "limit": 1, "countrycodes": "th"},
                       headers={"User-Agent": "bangsaen-flood-ai (student project)"}, timeout=30)
    res.raise_for_status()
    time.sleep(1.1)
    data = res.json()
    return (float(data[0]["lat"]), float(data[0]["lon"])) if data else (None, None)


def main():
    df = pd.read_csv(LOCATIONS)
    cache = {}
    if CACHE.exists():
        cache = {r.query: (r.latitude, r.longitude) for r in pd.read_csv(CACHE).itertuples()}
    lats, lons = [], []
    for r in df.itertuples():
        q = f"{r.location} {r.district} {r.province}"
        if q not in cache:
            cache[q] = lookup(q)
        lats.append(cache[q][0])
        lons.append(cache[q][1])
    df["latitude"], df["longitude"] = lats, lons
    df.to_csv(LOCATIONS, index=False, encoding="utf-8-sig")
    pd.DataFrame([{"query": q, "latitude": a, "longitude": b} for q, (a, b) in cache.items()]).to_csv(CACHE, index=False)


if __name__ == "__main__":
    main()