"""ทำความสะอาด, จัดกลุ่มเหตุการณ์ และสร้างไฟล์สำหรับติดป้าย (ไม่ทับป้ายเดิม)"""
import html
import os
import re

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from config import AREA_WORDS, LABELED, RAW
from train_model import keyword_rule

LABEL_COLS = ["is_flood", "is_target_area", "flood_status", "severity", "event_date", "label_source"]


def strip_html(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(s)))).strip()


def assign_events(df, known, threshold=0.6, days=3):
    """ข่าวหัวข้อคล้ายกันและห่างกันไม่เกิน N วัน = เหตุการณ์เดียวกัน (ควรตรวจซ้ำด้วยคน)"""
    sim = cosine_similarity(TfidfVectorizer(analyzer="char", ngram_range=(2, 4)).fit_transform(df["title"]))
    date = pd.to_datetime(df["published"], errors="coerce", utc=True, format="mixed")
    events = [known.get(n) for n in df["news_id"]]
    for i in range(len(df)):
        if events[i]:
            continue
        for j in range(len(df)):
            if events[j] and sim[i, j] >= threshold and abs((date.iloc[i] - date.iloc[j]).days) <= days:
                events[i] = events[j]
                break
        events[i] = events[i] or "E-" + df["news_id"].iloc[i]
    return events


def fill_labels():
    """เติม is_flood ที่ยังว่างเอง: ใช้ Claude ถ้ามี ANTHROPIC_API_KEY ถ้าไม่มี (หรือ AI ล้มเหลว) ใช้กฎคำสำคัญ"""
    if os.getenv("ANTHROPIC_API_KEY"):
        import ai_label
        ai_label.main("label", 10**6)
    df = pd.read_csv(LABELED, dtype=str).fillna("")
    empty = df["is_flood"] == ""
    if empty.any():
        text = df.loc[empty, "title"] + " " + df.loc[empty, "summary"] + " " + df.loc[empty, "content"].str[:2000]
        df.loc[empty, "is_flood"] = [str(v) for v in keyword_rule(text)]
        df.loc[empty, "label_source"] = "rule"
        df.to_csv(LABELED, index=False, encoding="utf-8-sig")
    print(df["label_source"].replace("", "human").value_counts().to_string())


def clean():
    df = pd.read_csv(RAW).fillna("")
    df = df[df["title"].str.strip() != ""].copy()
    df["title"] = df["title"].map(strip_html)
    df["summary"] = df["summary"].map(strip_html)
    if "content" not in df:
        df["content"] = ""
    df = df.drop_duplicates("link").drop_duplicates(["title", "source"]).reset_index(drop=True)

    old = pd.read_csv(LABELED, dtype=str).fillna("") if LABELED.exists() else pd.DataFrame()
    known = dict(zip(old["news_id"], old["event_id"])) if len(old) else {}
    df["event_id"] = assign_events(df, known)
    text = df["title"] + " " + df["content"]
    df["is_target_area"] = text.str.contains("|".join(AREA_WORDS)).astype(int).astype(str)
    for col in LABEL_COLS:
        if col not in df:
            df[col] = ""
    if len(old):
        df = df.set_index("news_id")
        prev = old.set_index("news_id")
        # ค่าที่คนกรอกไว้มาก่อน
        df.update(prev[LABEL_COLS + ["event_id"]].replace("", pd.NA))
        df = pd.concat([df, prev[~prev.index.isin(df.index)]]).reset_index()
    cols = ["news_id", "event_id", "fetched_at", "title", "summary", "content",
            "published", "source", "link"] + LABEL_COLS
    df[cols].to_csv(LABELED, index=False, encoding="utf-8-sig")
    print(f"{len(df)} ข่าว -> {LABELED}")
    fill_labels()


if __name__ == "__main__":
    clean()