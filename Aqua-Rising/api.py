"""FastAPI service for Bangsaen Flood AI. Run: uvicorn api:app --reload"""
import io
import json
import os
import re
from datetime import date
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import inspect

from config import DATA
from db import engine
from extract_info import extract, load_gazetteer
from test_model import predict

app = FastAPI(title="Bangsaen Flood AI")

_QUESTION_FILLERS = tuple(sorted((
    "อยู่มั้ย", "อยู่ไหม", "หรือไม่", "หรือยัง", "หรือเปล่า", "รึยัง", "มั้ย", "ไหม",
    "ตอนนี้", "ขณะนี้", "วันนี้", "ช่วยดู", "หน่อย", "ครับ", "ค่ะ", "คะ", "นะ",
), key=len, reverse=True))
_FLOOD_FILLERS = tuple(sorted((
    "มีน้ำท่วม", "เกิดน้ำท่วม", "น้ำท่วมขัง", "น้ำท่วม", "ท่วมขัง", "ท่วม",
), key=len, reverse=True))
_LAT_KEYS = ("latitude", "lat", "y")
_LON_KEYS = ("longitude", "lon", "lng", "long", "x")
_NAME_KEYS = ("station_name", "name", "station", "title", "code")
_overlay_cache = {"key": None, "png": None, "bounds": None, "message": ""}


class Article(BaseModel):
    text: str


def _records(df):
    if df is None or df.empty:
        return []
    return json.loads(df.to_json(orient="records", force_ascii=False, date_format="iso"))


def _table_columns(table):
    if not inspect(engine).has_table(table):
        return set()
    return {c["name"] for c in inspect(engine).get_columns(table)}


def _read_table(table):
    if not _table_columns(table):
        return pd.DataFrame()
    return pd.read_sql(table, engine)


def _place_names():
    loc = _read_table("locations")
    names = []
    for col in ("location", "subdistrict", "district", "province"):
        if col in loc.columns:
            names.extend(loc[col].dropna().astype(str).str.strip().tolist())
    return sorted({name for name in names if len(name) >= 3}, key=len, reverse=True)


def keyword_terms(keyword):
    """Keep the raw query and a shorter place-like phrase.

    A question such as "ตอนนี้ซอยสดใสน้ำท่วมอยู่มั้ย" also searches "ซอยสดใส",
    plus any stored place name that appears inside the question.
    """
    raw = " ".join(str(keyword or "").split())
    terms = []

    def add(value):
        value = value.strip(" ?\"'")
        if len(value) >= 2 and value.casefold() not in {item.casefold() for item in terms}:
            terms.append(value)

    add(raw)
    reduced = raw
    for group in (_QUESTION_FILLERS, _FLOOD_FILLERS):
        for filler in group:
            reduced = reduced.replace(filler, " ")
    reduced = re.sub(r"^(?:แถว|บริเวณ|โซน|ตรง|ที่)\s*", "", " ".join(reduced.split())).strip()
    if len(reduced) >= 3:
        add(reduced)
    folded = raw.casefold()
    matched = [name for name in _place_names() if name.casefold() in folded]
    kept = []
    for name in matched:
        # "บางแสน" is already covered when the question names "หาดบางแสน".
        if any(name.casefold() != longer.casefold() and name.casefold() in longer.casefold() for longer in kept):
            continue
        kept.append(name)
        add(name)
        if len(terms) >= 8:
            break
    return terms


def _published_local(series):
    return pd.to_datetime(series, errors="coerce", utc=True, format="mixed").dt.tz_convert("Asia/Bangkok")


def _contains(series, needle):
    return series.fillna("").astype(str).str.casefold().str.contains(needle.casefold(), regex=False)


def filtered_news(flood_only=True, area_only=False, limit=500, start_date=None, end_date=None, keyword=None):
    df = _read_table("news")
    if df.empty:
        return df
    if flood_only and "predicted_flood" in df.columns:
        df = df[pd.to_numeric(df["predicted_flood"], errors="coerce").fillna(0).astype(int) == 1]
    if area_only and "is_target_area" in df.columns:
        df = df[df["is_target_area"].astype(str).str.strip().isin(["1", "1.0"])]
    if (start_date or end_date) and "published" in df.columns:
        published = _published_local(df["published"])
        mask = published.notna()
        if start_date:
            mask &= published.dt.date >= start_date
        if end_date:
            mask &= published.dt.date <= end_date
        df = df.loc[mask]
    if keyword and not df.empty:
        terms = keyword_terms(keyword)
        loc = _read_table("locations")
        text_cols = [c for c in ("title", "summary", "content", "source") if c in df.columns]
        loc_cols = [c for c in ("location", "subdistrict", "district", "province") if c in loc.columns]
        mask = pd.Series(False, index=df.index)
        news_ids = df["news_id"].astype(str) if "news_id" in df.columns else pd.Series("", index=df.index)
        for term in terms:
            for col in text_cols:
                mask |= _contains(df[col], term)
            if loc_cols and "news_id" in loc.columns:
                hit = pd.Series(False, index=loc.index)
                for col in loc_cols:
                    hit |= _contains(loc[col], term)
                mask |= news_ids.isin(set(loc.loc[hit, "news_id"].astype(str)))
        df = df.loc[mask]
    if "published" in df.columns and not df.empty:
        df = df.assign(_published=_published_local(df["published"]))
        df = df.sort_values("_published", ascending=False, na_position="last").drop(columns=["_published"])
    return df.head(int(limit))


def _pick(row, keys):
    lowered = {str(key).lower(): value for key, value in row.items()}
    for key in keys:
        value = lowered.get(key)
        if value not in (None, ""):
            return value
    return None


def station_rows(payload):
    """Normalize a SWOC JSON document into station records. Never invent readings."""
    data = payload
    if isinstance(payload, dict):
        for key in ("stations", "data", "items", "result", "features"):
            if isinstance(payload.get(key), list):
                data = payload[key]
                break
        else:
            data = [payload] if any(str(key).lower() in _LAT_KEYS for key in payload) else []
    if not isinstance(data, list):
        return []

    stations = []
    for item in data:
        if not isinstance(item, dict):
            continue
        props = item.get("properties") if isinstance(item.get("properties"), dict) else item
        geometry = item.get("geometry") if isinstance(item.get("geometry"), dict) else {}
        coords = geometry.get("coordinates") if isinstance(geometry.get("coordinates"), (list, tuple)) else None
        lat, lon = _pick(props, _LAT_KEYS), _pick(props, _LON_KEYS)
        if coords and len(coords) >= 2 and (lat is None or lon is None):
            lon, lat = coords[0], coords[1]
        station = {"name": _pick(props, _NAME_KEYS), "latitude": lat, "longitude": lon}
        skip = set(_LAT_KEYS) | set(_LON_KEYS) | set(_NAME_KEYS)
        for key, value in props.items():
            if str(key).lower() in skip or isinstance(value, (dict, list)):
                continue
            station[key] = value
        stations.append(station)
    return stations


def _swoc_document():
    path = Path(DATA) / "swoc.json"
    url = os.getenv("SWOC_URL")
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            return {"available": False, "stations": [], "message": f"อ่าน data/swoc.json ไม่ได้: {exc}"}
        return {"available": True, "source": "cached_file", "stations": station_rows(payload),
                "message": "อ่านข้อมูลสถานีจาก data/swoc.json"}
    if not url:
        return {"available": False, "stations": [], "message": "ยังไม่ได้กำหนด SWOC_URL และไม่มีไฟล์ data/swoc.json"}
    try:
        import requests
        headers = {"Authorization": f"Bearer {os.getenv('SWOC_TOKEN')}"} if os.getenv("SWOC_TOKEN") else {}
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"SWOC API ใช้งานไม่ได้: {exc}") from exc
    return {"available": True, "source": "live_api", "stations": station_rows(payload),
            "message": "เชื่อมต่อ SWOC API แล้ว"}


def _sentinel_overlay():
    path = Path(DATA) / "flood_mask.tif"
    if not path.exists():
        return None, None, "ยังไม่มีไฟล์ data/flood_mask.tif"
    key = (path.stat().st_mtime_ns, path.stat().st_size)
    if _overlay_cache["key"] == key:
        return _overlay_cache["png"], _overlay_cache["bounds"], _overlay_cache["message"]
    try:
        import numpy as np
        import rasterio
        from PIL import Image
        from rasterio.enums import Resampling
        from rasterio.warp import transform_bounds
    except ImportError:
        return None, None, "ยังไม่ได้ติดตั้ง rasterio จึงอ่าน flood_mask.tif ไม่ได้"

    try:
        with rasterio.open(path) as src:
            if src.crs:
                west, south, east, north = transform_bounds(src.crs, "EPSG:4326", *src.bounds, densify_pts=21)
            else:
                west, south, east, north = src.bounds
            if not (-180 <= west <= 180 and -180 <= east <= 180 and -90 <= south <= 90 and -90 <= north <= 90):
                return None, None, "ไฟล์ flood_mask.tif ไม่มีระบบพิกัดที่วางบนแผนที่ได้"
            scale = min(1.0, 800 / max(src.height, src.width, 1))
            out_h = max(1, int(round(src.height * scale)))
            out_w = max(1, int(round(src.width * scale)))
            band = src.read(1, out_shape=(out_h, out_w), resampling=Resampling.nearest, masked=True)
    except Exception as exc:
        return None, None, f"อ่าน flood_mask.tif ไม่ได้: {exc}"

    flood = (~np.ma.getmaskarray(band)) & (np.ma.getdata(band) > 0)
    rgba = np.zeros((flood.shape[0], flood.shape[1], 4), dtype=np.uint8)
    rgba[flood] = (220, 38, 38, 170)
    buffer = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buffer, format="PNG")
    count = int(flood.sum())
    message = (f"แสดงชั้น Sentinel-1 แล้ว ({count} พิกเซลในภาพย่อ)" if count
               else "อ่าน flood_mask.tif ได้ แต่ไม่พบพิกเซลน้ำท่วม")
    bounds = [[float(south), float(west)], [float(north), float(east)]]
    _overlay_cache.update(key=key, png=buffer.getvalue(), bounds=bounds, message=message)
    return _overlay_cache["png"], bounds, message


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/news")
def news(
    flood_only: bool = True,
    area_only: bool = False,
    limit: int = Query(500, ge=1, le=5000),
    start_date: date | None = None,
    end_date: date | None = None,
    keyword: str | None = Query(None, min_length=1, max_length=150),
):
    return _records(filtered_news(flood_only, area_only, limit, start_date, end_date, keyword))


@app.get("/locations")
def locations(
    flood_only: bool = True,
    area_only: bool = False,
    limit: int = Query(5000, ge=1, le=5000),
    start_date: date | None = None,
    end_date: date | None = None,
    keyword: str | None = Query(None, min_length=1, max_length=150),
):
    news_df = filtered_news(flood_only, area_only, limit, start_date, end_date, keyword)
    loc = _read_table("locations")
    if news_df.empty or loc.empty or "news_id" not in news_df.columns or "news_id" not in loc.columns:
        return []
    keep = ["news_id"] + [c for c in ("title", "link", "published", "severity", "source") if c in news_df.columns]
    merged = loc.copy()
    merged["news_id"] = merged["news_id"].astype(str)
    selected = news_df[keep].copy()
    selected["news_id"] = selected["news_id"].astype(str)
    return _records(merged.merge(selected, on="news_id", how="inner"))


@app.get("/gistda")
def gistda():
    path = Path(DATA) / "gistda_flood.geojson"
    if not path.exists():
        return {"type": "FeatureCollection", "features": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {"type": "FeatureCollection", "features": []}
    if not isinstance(payload, dict):
        return {"type": "FeatureCollection", "features": []}
    return payload


@app.get("/rainfall")
def rain():
    path = Path(DATA) / "rainfall.csv"
    if not path.exists():
        return []
    try:
        return pd.read_csv(path).fillna(0).to_dict("records")
    except (OSError, pd.errors.ParserError, ValueError):
        return []


@app.get("/trend")
def monthly_trend(start_date: date | None = None, end_date: date | None = None):
    try:
        from analysis import trend
        series = trend(start_date=start_date, end_date=end_date)
        return [{"month": str(month), "events": int(count)} for month, count in series.items()]
    except (OSError, KeyError, ValueError, pd.errors.ParserError):
        return []


@app.get("/cross-check")
def gistda_cross_check(radius_km: float = Query(2.0, gt=0, le=50)):
    try:
        from analysis import cross_check
        frame = cross_check(radius_km=radius_km)
        if "gistda_nearby" in frame.columns:
            frame["gistda_nearby"] = frame["gistda_nearby"].astype(bool)
        return frame.to_dict("records")
    except (OSError, KeyError, ValueError, pd.errors.ParserError, json.JSONDecodeError):
        return []


@app.get("/swoc")
def swoc_status():
    return _swoc_document()


@app.get("/sentinel")
@app.get("/sentinel-1/status")
def sentinel_status():
    png, bounds, message = _sentinel_overlay()
    return {"available": png is not None, "bounds": bounds, "message": message,
            "image": "/sentinel-1/overlay.png" if png is not None else None}


@app.get("/sentinel-1/overlay.png")
def sentinel_png():
    png, _bounds, message = _sentinel_overlay()
    if png is None:
        raise HTTPException(status_code=404, detail=message)
    return Response(content=png, media_type="image/png")


@app.post("/analyze")
def analyze(article: Article):
    probability = predict(article.text)
    info = extract(article.text, load_gazetteer()) if probability >= 0.5 else None
    return {"is_flood": int(probability >= 0.5), "probability": probability, "info": info}
