"""Streamlit dashboard. Run: streamlit run dashboard.py"""
import base64
from datetime import date
from html import escape
from math import cos, pi, sin

import folium
import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from streamlit_folium import st_folium

from config import API_URL


def get(path, **params):
    response = requests.get(API_URL.rstrip("/") + path, params=params, timeout=30)
    response.raise_for_status()
    return response.json()


def safe_get(path, fallback, **params):
    try:
        return get(path, **params)
    except requests.RequestException as exc:
        st.warning(f"โหลดข้อมูล {path} ไม่สำเร็จ: {exc}")
        return fallback


def severity_style(value):
    value = str(value or "").strip().lower()
    if value in {"high", "สูง", "3", "critical"}:
        return "red", "สูง"
    if value in {"medium", "moderate", "ปานกลาง", "2"}:
        return "orange", "ปานกลาง"
    if value in {"low", "ต่ำ", "1"}:
        return "green", "ต่ำ"
    return "gray", "ไม่ระบุ"


def gistda_badge(news_id, lookup):
    match = lookup.get(str(news_id))
    if match is None:
        return "ยังตรวจไม่ได้"
    if match is True or str(match).lower() in {"true", "1"}:
        return "ใกล้พื้นที่ GISTDA"
    return "ไม่พบพื้นที่ใกล้เคียง"


def safe_get_bytes(path):
    try:
        response = requests.get(API_URL.rstrip("/") + path, timeout=30)
        response.raise_for_status()
        return response.content
    except requests.RequestException as exc:
        st.warning(f"โหลดข้อมูล {path} ไม่สำเร็จ: {exc}")
        return None


def format_bangkok_time(series):
    parsed = pd.to_datetime(series, errors="coerce", utc=True, format="mixed")
    formatted = parsed.dt.tz_convert("Asia/Bangkok").dt.strftime("%Y-%m-%d %H:%M")
    return formatted.fillna(series.fillna("").astype(str))


def offset_if_duplicate(lat, lon, seen_counts):
    key = (round(lat, 5), round(lon, 5))
    idx = seen_counts.get(key, 0)
    seen_counts[key] = idx + 1
    if idx == 0:
        return lat, lon
    angle = (idx * 137.5) * pi / 180.0
    radius = 0.00045 * (1 + (idx - 1) // 6)
    return lat + radius * sin(angle), lon + radius * cos(angle)


def valid_coord(value, low, high):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or not low <= number <= high:
        return None
    return number


st.set_page_config(page_title="Bangsaen Flood AI", page_icon="🌊", layout="wide")
st.title("🌊 Bangsaen Flood AI Dashboard")
st.caption("ระบบติดตามข่าวน้ำท่วมและข้อมูลพื้นที่ประกอบ — ตรวจสอบวันที่เผยแพร่และแหล่งข่าวก่อนตัดสินใจ")

with st.sidebar:
    st.header("ตัวกรองข้อมูล")
    area_only = st.checkbox("เฉพาะพื้นที่บางแสน", value=True)
    today = date.today()
    default_start = date(2013, 1, 1)
    date_range = st.date_input("ช่วงวันที่เผยแพร่ข่าว", value=(default_start, today))
    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_date, end_date = min(date_range), max(date_range)
    elif isinstance(date_range, (tuple, list)) and len(date_range) == 1:
        start_date = end_date = date_range[0]
    else:
        start_date, end_date = default_start, today
    keyword = st.text_input(
        "ค้นหาข่าวหรือสถานที่",
        placeholder="เช่น ตอนนี้ซอยสดใสน้ำท่วมอยู่มั้ย",
    )
    radius_km = st.slider("รัศมีตรวจสอบ GISTDA (กม.)", min_value=0.5, max_value=10.0, value=2.0, step=0.5)

params = {
    "area_only": area_only,
    "limit": 5000,
    "start_date": start_date.isoformat(),
    "end_date": end_date.isoformat(),
}
if keyword.strip():
    params["keyword"] = keyword.strip()

news = pd.DataFrame(safe_get("/news", [], **params))
locations = safe_get("/locations", [], **params)
gistda = safe_get("/gistda", {"type": "FeatureCollection", "features": []})
cross_checks = safe_get("/cross-check", [], radius_km=radius_km)
trend_records = safe_get("/trend", [], start_date=start_date.isoformat(), end_date=end_date.isoformat())
rain_records = safe_get("/rainfall", [])
swoc = safe_get("/swoc", {"available": False, "stations": [], "message": "ยังตรวจสอบ SWOC ไม่ได้"})
sentinel = safe_get("/sentinel-1/status", {"available": False, "bounds": None, "message": "ยังตรวจสอบ Sentinel-1 ไม่ได้"})

if not news.empty and "published" in news.columns:
    news = news.assign(_published=pd.to_datetime(news["published"], errors="coerce", utc=True, format="mixed"))
    news = news.sort_values("_published", ascending=False, na_position="last").drop(columns=["_published"])

cross_df = pd.DataFrame(cross_checks)
cross_lookup = {}
if not cross_df.empty and {"news_id", "gistda_nearby"}.issubset(cross_df.columns):
    flags = cross_df["gistda_nearby"].map(lambda value: value is True or str(value).lower() in {"true", "1"})
    cross_lookup = flags.groupby(cross_df["news_id"].astype(str)).any().to_dict()

if not news.empty and "news_id" in news.columns:
    news["GISTDA"] = news["news_id"].map(lambda news_id: gistda_badge(news_id, cross_lookup))
    near_count = int(news["GISTDA"].eq("ใกล้พื้นที่ GISTDA").sum())
else:
    near_count = 0
high_count = 0
if not news.empty and "severity" in news.columns:
    high_count = int(news["severity"].astype(str).str.lower().isin(["high", "สูง", "3", "critical"]).sum())

c1, c2, c3 = st.columns(3)
c1.metric("ข่าวน้ำท่วม", len(news))
c2.metric("ข่าวที่หมุดอยู่ใกล้ GISTDA", near_count)
c3.metric("ข่าวระดับรุนแรงสูง", high_count)

st.subheader("แผนที่สถานการณ์น้ำท่วม")
map_obj = folium.Map(location=[13.2838, 100.9155], zoom_start=13, control_scale=True)
if gistda.get("features"):
    properties = (gistda["features"][0].get("properties") or {})
    folium.GeoJson(
        gistda,
        name="พื้นที่น้ำท่วม GISTDA",
        style_function=lambda feature: {"color": "#2563eb", "weight": 2, "fillColor": "#60a5fa", "fillOpacity": 0.25},
        tooltip=folium.GeoJsonTooltip(fields=list(properties.keys())[:4]) if properties else None,
    ).add_to(map_obj)

if sentinel.get("available") and sentinel.get("bounds"):
    overlay_path = sentinel.get("image") or "/sentinel-1/overlay.png"
    overlay_bytes = safe_get_bytes(overlay_path)
    if overlay_bytes:
        overlay_uri = "data:image/png;base64," + base64.b64encode(overlay_bytes).decode("ascii")
        folium.raster_layers.ImageOverlay(
            image=overlay_uri,
            bounds=sentinel["bounds"],
            opacity=0.65,
            name="ชั้นวิเคราะห์ Sentinel-1",
        ).add_to(map_obj)

news_layer = folium.FeatureGroup(name="ตำแหน่งข่าว")
shown = 0
seen_coords = {}
for point in locations:
    lat = valid_coord(point.get("latitude"), -90, 90)
    lon = valid_coord(point.get("longitude"), -180, 180)
    if lat is None or lon is None:
        continue
    marker_lat, marker_lon = offset_if_duplicate(lat, lon, seen_coords)
    color, severity_label = severity_style(point.get("severity"))
    badge = gistda_badge(point.get("news_id"), cross_lookup)
    location_name = escape(str(point.get("location") or "ไม่ระบุพื้นที่"))
    title = escape(str(point.get("title") or "ไม่มีหัวข้อข่าว"))
    published = escape(str(point.get("published") or "ไม่ระบุวันที่"))
    source = escape(str(point.get("source") or "ไม่ระบุแหล่งข่าว"))
    level = valid_coord(point.get("water_level_cm"), 0, 10000)
    level_text = f"{level:.0f} ซม." if level is not None else "ไม่ระบุระดับน้ำ"
    popup_html = (
        f"<b>{title}</b><br>พื้นที่: {location_name}<br>ความรุนแรง: {severity_label}"
        f"<br>ระดับน้ำ: {level_text}<br>วันที่เผยแพร่: {published}"
        f"<br>แหล่งข่าว: {source}<br>GISTDA: {escape(badge)}"
    )
    if point.get("link"):
        popup_html += f'<br><a href="{escape(str(point["link"]), quote=True)}" target="_blank">เปิดแหล่งข่าว</a>'
    folium.Marker(
        [marker_lat, marker_lon],
        popup=folium.Popup(popup_html, max_width=350),
        tooltip=f"{location_name} — {severity_label}",
        icon=folium.Icon(color=color, icon="info-sign"),
    ).add_to(news_layer)
    shown += 1
news_layer.add_to(map_obj)

swoc_layer = folium.FeatureGroup(name="สถานี SWOC", show=True)
swoc_shown = 0
for station in swoc.get("stations") or []:
    lat = valid_coord(station.get("latitude"), -90, 90)
    lon = valid_coord(station.get("longitude"), -180, 180)
    if lat is None or lon is None:
        continue
    name = escape(str(station.get("name") or "สถานี SWOC"))
    details = "<br>".join(
        f"{escape(str(key))}: {escape(str(value))}"
        for key, value in station.items()
        if key not in {"name", "latitude", "longitude"} and value not in (None, "")
    )
    folium.Marker(
        [lat, lon],
        popup=folium.Popup(f"<b>{name}</b><br>{details}" if details else f"<b>{name}</b>", max_width=320),
        tooltip=station.get("name") or "สถานี SWOC",
        icon=folium.Icon(color="blue", icon="tint", prefix="fa"),
    ).add_to(swoc_layer)
    swoc_shown += 1
if swoc_shown:
    swoc_layer.add_to(map_obj)

folium.LayerControl(collapsed=False).add_to(map_obj)
st_folium(map_obj, use_container_width=True, height=520, returned_objects=[])
st.caption(
    "สีหมุดข่าว: 🟢 ต่ำ | 🟠 ปานกลาง | 🔴 สูง | ⚪ ไม่ระบุ — "
    "การไม่พบจุด GISTDA ใกล้หมุดไม่ได้หมายความว่าข่าวเป็นเท็จ "
    "เพราะระบบวัดระยะจากจุดพิกัดใน GeoJSON ไม่ใช่พื้นที่ polygon"
)
st.caption(f"Sentinel-1: {sentinel.get('message', 'ยังไม่มีข้อมูล')}")
if shown == 0:
    st.info("ยังไม่มีพิกัดข่าวในช่วงวันที่หรือคำค้นนี้สำหรับแสดงบนแผนที่")

left, right = st.columns(2)
with left:
    st.subheader("แนวโน้มเหตุการณ์น้ำท่วมรายเดือน")
    trend_df = pd.DataFrame(trend_records)
    if not trend_df.empty and {"month", "events"}.issubset(trend_df.columns):
        st.plotly_chart(
            px.bar(trend_df, x="month", y="events", labels={"month": "เดือน", "events": "จำนวนเหตุการณ์"}),
            width="stretch",
        )
    else:
        st.info("ยังไม่มีข้อมูลแนวโน้มรายเดือนในช่วงวันที่เลือก")

with right:
    st.subheader("ข่าวตามคำค้นและช่วงวันที่")
    if keyword.strip():
        st.caption(f'ผลการค้นหา “{keyword.strip()}” จากชื่อข่าว เนื้อหา และสถานที่ที่รวบรวมไว้')
    st.caption("ผลค้นหาเป็นข่าวที่ระบบเก็บไว้ ต้องดูวันที่เผยแพร่และแหล่งข่าวประกอบ ไม่ได้ยืนยันว่าสถานที่นั้นกำลังน้ำท่วมอยู่ในขณะนี้")
    if not news.empty:
        display_cols = [c for c in ["published", "source", "title", "severity", "flood_status", "GISTDA", "link"] if c in news.columns]
        news_display = news[display_cols].copy()
        if "published" in news_display.columns:
            news_display["published"] = format_bangkok_time(news_display["published"])
        st.dataframe(
            news_display,
            column_config={"link": st.column_config.LinkColumn("แหล่งข่าว", display_text="เปิดข่าว")},
            hide_index=True,
            width="stretch",
        )
    else:
        st.info("ไม่พบข่าวที่ตรงกับคำค้นหรือช่วงวันที่นี้ — ไม่ควรตีความว่าไม่มีน้ำท่วม")

st.subheader("ปริมาณฝนรายวัน")
rain_df = pd.DataFrame(rain_records)
if not rain_df.empty and {"date", "rain_mm"}.issubset(rain_df.columns):
    st.plotly_chart(
        px.bar(
            rain_df, x="date", y="rain_mm",
            labels={"date": "วันที่", "rain_mm": "ปริมาณฝน (มม.)"},
            title="ข้อมูลแบบจำลอง Open-Meteo ไม่ใช่สถานีวัดของรัฐ",
        ),
        width="stretch",
    )
else:
    st.info("ยังไม่มีข้อมูลปริมาณฝน")

st.subheader("สถานีตรวจวัดน้ำ SWOC")
stations = pd.DataFrame(swoc.get("stations") or [])
if swoc.get("available") and not stations.empty:
    st.caption(swoc.get("message", "เชื่อมต่อข้อมูลสถานีแล้ว"))
    st.dataframe(stations, hide_index=True, width="stretch")
elif swoc.get("available"):
    st.info("เชื่อมต่อ SWOC ได้ แต่ยังไม่พบรายการสถานีในรูปแบบที่อ่านได้")
else:
    st.info(swoc.get("message", "ยังไม่มีข้อมูลสถานี SWOC"))

st.subheader("ส่งออกข้อมูล")
if not news.empty:
    csv_bytes = news.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "ดาวน์โหลดข้อมูลข่าวที่กรองแล้ว (CSV)",
        data=csv_bytes,
        file_name=f"bangsaen_flood_news_{start_date.isoformat()}_{end_date.isoformat()}.csv",
        mime="text/csv",
    )
else:
    st.button("ดาวน์โหลดข้อมูล CSV", disabled=True)
