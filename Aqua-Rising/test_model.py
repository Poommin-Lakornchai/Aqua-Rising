import sys

import joblib

from config import MODEL


def predict(text):
    model = joblib.load(MODEL)
    return float(model.predict_proba([text])[0][1])


if __name__ == "__main__":
    text = " ".join(sys.argv[1:]) or "ฝนตกหนัก น้ำท่วมขังถนนหน้าหาดบางแสน"
    p = predict(text)
    print(f"is_flood={int(p >= 0.5)} (ความน่าจะเป็น {p:.2f})")