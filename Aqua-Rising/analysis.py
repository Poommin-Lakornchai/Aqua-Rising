"""Monthly flood trends and GISTDA proximity checks."""
import json
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

import pandas as pd

from config import DATA, LABELED, LOCATIONS


def _empty_trend():
    return pd.Series(dtype="int64", name="events")


def trend(start_date=None, end_date=None):
    """Return monthly unique event counts from the labeled dataset.

    Dates are interpreted in Asia/Bangkok. Rows without a usable event id
    are skipped so a blank id is not counted as one event.
    """
    path = Path(LABELED)
    if not path.exists():
        return _empty_trend()
    try:
        df = pd.read_csv(path, dtype=str).fillna("")
    except (OSError, pd.errors.ParserError, UnicodeError, ValueError):
        return _empty_trend()

    required = {"is_flood", "is_target_area", "published", "event_id"}
    if not required.issubset(df.columns):
        return _empty_trend()

    df = df[
        df["is_flood"].astype(str).str.strip().str.startswith("1")
        & df["is_target_area"].astype(str).str.strip().isin(["1", "1.0"])
    ].copy()
    dates = pd.to_datetime(df["published"], errors="coerce", utc=True, format="mixed")
    df = df.assign(_date=dates).dropna(subset=["_date"])
    df["_date"] = df["_date"].dt.tz_convert("Asia/Bangkok")
    df = df[df["event_id"].astype(str).str.strip() != ""]

    if start_date:
        df = df[df["_date"].dt.date >= pd.Timestamp(start_date).date()]
    if end_date:
        df = df[df["_date"].dt.date <= pd.Timestamp(end_date).date()]
    if df.empty:
        return _empty_trend()

    result = df.groupby(df["_date"].dt.strftime("%Y-%m"))["event_id"].nunique()
    result.name = "events"
    return result.sort_index()


def km(lat1, lon1, lat2, lon2):
    a = sin(radians(lat2 - lat1) / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lon2 - lon1) / 2) ** 2
    a = min(1.0, max(0.0, a))
    return 12742 * asin(sqrt(a))


def points(coords):
    if isinstance(coords, (list, tuple)) and coords and isinstance(coords[0], (int, float)):
        if len(coords) >= 2:
            yield float(coords[0]), float(coords[1])
        return
    if isinstance(coords, (list, tuple)):
        for item in coords:
            yield from points(item)


def _empty_cross_check():
    return pd.DataFrame(columns=["news_id", "location", "gistda_nearby"])


def cross_check(radius_km=2.0):
    """Match location records to GISTDA geometry by proximity.

    Distance is measured to coordinate points in the GeoJSON, not to the
    interior of a polygon. A negative match is not evidence that a news
    report is false: satellite time and publication time can differ.
    """
    try:
        radius_km = float(radius_km)
    except (TypeError, ValueError):
        radius_km = 2.0
    if radius_km <= 0:
        radius_km = 2.0

    geo_path = Path(DATA) / "gistda_flood.geojson"
    locations_path = Path(LOCATIONS)
    if not geo_path.exists() or not locations_path.exists():
        return _empty_cross_check()

    try:
        geo = json.loads(geo_path.read_text(encoding="utf-8"))
        loc = pd.read_csv(locations_path)
    except (OSError, UnicodeError, json.JSONDecodeError, pd.errors.ParserError, ValueError):
        return _empty_cross_check()
    if not isinstance(geo, dict) or not {"latitude", "longitude"}.issubset(loc.columns):
        return _empty_cross_check()

    pts = []
    for feature in geo.get("features") or []:
        if not isinstance(feature, dict):
            continue
        geometry = feature.get("geometry") or {}
        if not isinstance(geometry, dict):
            continue
        try:
            pts.extend(
                (lon, lat) for lon, lat in points(geometry.get("coordinates"))
                if -180 <= lon <= 180 and -90 <= lat <= 90
            )
        except (TypeError, ValueError):
            continue

    loc["latitude"] = pd.to_numeric(loc["latitude"], errors="coerce")
    loc["longitude"] = pd.to_numeric(loc["longitude"], errors="coerce")
    loc = loc.dropna(subset=["latitude", "longitude"]).copy()
    loc = loc[loc["latitude"].between(-90, 90) & loc["longitude"].between(-180, 180)]
    if loc.empty:
        return _empty_cross_check()

    if not pts:
        loc["gistda_nearby"] = False
    else:
        loc["gistda_nearby"] = [
            any(km(float(row.latitude), float(row.longitude), lat, lon) <= radius_km for lon, lat in pts)
            for row in loc.itertuples()
        ]
    loc["gistda_nearby"] = loc["gistda_nearby"].astype(bool)
    cols = [c for c in ["news_id", "location", "gistda_nearby"] if c in loc.columns or c == "gistda_nearby"]
    return loc[cols].reset_index(drop=True)
