"""พื้นที่น้ำท่วมจาก GISTDA (ต้องตั้ง GISTDA_API_KEY)"""
import json
import os
import sys

import requests

from config import DATA

BASE = "https://api-gateway.gistda.or.th/api/2.0/resources/features/flood"


def fetch(period="7days", province="20", page=500):  # 20 = ชลบุรี
    features, offset = [], 0
    while True:
        res = requests.get(f"{BASE}/{period}", headers={"API-Key": os.environ["GISTDA_API_KEY"]},
                           params={"pv_idn": province, "limit": page, "offset": offset}, timeout=60)
        res.raise_for_status()
        batch = res.json().get("features", [])
        features += batch
        if len(batch) < page:
            return {"type": "FeatureCollection", "features": features}
        offset += page


if __name__ == "__main__":
    period = sys.argv[1] if len(sys.argv) > 1 else "7days"
    data = fetch(period)
    (DATA / "gistda_flood.geojson").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(len(data["features"]), "พื้นที่")