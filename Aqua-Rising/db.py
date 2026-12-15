"""โหลด CSV และผลจากโมเดลเข้าฐานข้อมูล (SQLite หรือ PostgreSQL ผ่าน DATABASE_URL)"""
import joblib
import pandas as pd
from sqlalchemy import create_engine

from config import DB_URL, LABELED, LOCATIONS, MODEL
from extract_info import extract, load_gazetteer

engine = create_engine(DB_URL)


def sync():
    df = pd.read_csv(LABELED, dtype=str).fillna("")
    text = df["title"] + " " + df["summary"] + " " + df["content"].str[:2000]
    df["flood_prob"] = joblib.load(MODEL).predict_proba(text)[:, 1]
    df["predicted_flood"] = (df["flood_prob"] >= 0.5).astype(int)
    gaz = load_gazetteer()
    info = [extract(t, gaz) for t in text]
    for col in ["flood_status", "severity"]:
        auto = [i[col] if p else "not_reported" for i, p in zip(info, df["predicted_flood"])]
        df[col] = df[col].where(df[col] != "", pd.Series(auto, index=df.index))
    df.to_sql("news", engine, if_exists="replace", index=False)
    if LOCATIONS.exists():
        loc = pd.read_csv(LOCATIONS)
        for col in ["latitude", "longitude"]:
            if col not in loc:
                loc[col] = float("nan")
        loc.to_sql("locations", engine, if_exists="replace", index=False)
    print(f"บันทึก {len(df)} ข่าว")


if __name__ == "__main__":
    sync()