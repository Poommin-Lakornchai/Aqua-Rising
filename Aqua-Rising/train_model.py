import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, cross_val_score
from sklearn.pipeline import Pipeline

from config import LABELED, MODEL, TEST_IDS


def load_data():
    df = pd.read_csv(LABELED, dtype=str).fillna("")
    df = df[df["is_flood"].isin(["0", "1", "0.0", "1.0"])].copy()
    df["y"] = df["is_flood"].astype(float).astype(int)
    df["text"] = df["title"] + " " + df["summary"] + " " + df["content"].str[:2000]
    return df.reset_index(drop=True)


def split(df):
    gss = GroupShuffleSplit(n_splits=1, test_size=0.15, random_state=42)
    tr, te = next(gss.split(df, df["y"], df["event_id"]))
    return df.iloc[tr], df.iloc[te]


def keyword_rule(texts):
    return [int(("น้ำท่วม" in t or "ท่วมขัง" in t) and "ป้องกันน้ำท่วม" not in t) for t in texts]


def main():
    df = load_data()
    if df["y"].nunique() < 2 or df["event_id"].nunique() < 10:
        raise SystemExit("ต้องมีป้ายทั้ง 0 และ 1 และอย่างน้อย 10 เหตุการณ์")
    train, test = split(df)
    model = Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char", ngram_range=(2, 5), min_df=2)),
        ("clf", LogisticRegression(max_iter=1000, class_weight="balanced")),
    ])
    cv = cross_val_score(model, train["text"], train["y"], groups=train["event_id"],
                         cv=GroupKFold(5), scoring="f1")
    print(f"CV F1: {cv.mean():.3f} +/- {cv.std():.3f}")
    model.fit(train["text"], train["y"])
    print(f"กฎคำสำคัญ F1: {f1_score(test['y'], keyword_rule(test['text']), zero_division=0):.3f}")
    print("โมเดลบนชุด Test:")
    print(classification_report(test["y"], model.predict(test["text"]), digits=3, zero_division=0))
    joblib.dump(model, MODEL)
    TEST_IDS.write_text("\n".join(test["news_id"]))


if __name__ == "__main__":
    main()