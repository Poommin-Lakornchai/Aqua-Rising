"""Rainfall and optional SWOC data integrations."""
import json
import os
from pathlib import Path

import pandas as pd
import requests

from config import DATA


def rainfall(lat=13.2838, lon=100.9155, days=7):
    """Open-Meteo model rainfall; this is not an official government gauge."""
    response = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        timeout=30,
        params={
            "latitude": lat, "longitude": lon,
            "daily": "precipitation_sum", "past_days": days,
            "forecast_days": 1, "timezone": "Asia/Bangkok",
        },
    )
    response.raise_for_status()
    daily = response.json()["daily"]
    return pd.DataFrame({"date": daily["time"], "rain_mm": daily["precipitation_sum"]})


def swoc():
    """Fetch SWOC only when SWOC_URL is configured with its real API schema."""
    url = os.getenv("SWOC_URL")
    if not url:
        raise RuntimeError("ยังไม่ได้กำหนด SWOC_URL")
    token = os.getenv("SWOC_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.json()


if __name__ == "__main__":
    Path(DATA).mkdir(parents=True, exist_ok=True)
    rainfall().to_csv(Path(DATA) / "rainfall.csv", index=False)
    if os.getenv("SWOC_URL"):
        (Path(DATA) / "swoc.json").write_text(
            json.dumps(swoc(), ensure_ascii=False), encoding="utf-8"
        )
