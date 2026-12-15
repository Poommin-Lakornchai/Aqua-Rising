import os
from pathlib import Path

ROOT = Path(__file__).parent
DATA, MODELS = ROOT / "data", ROOT / "models"
DATA.mkdir(exist_ok=True)
MODELS.mkdir(exist_ok=True)

RAW = DATA / "news_raw.csv"
LABELED = DATA / "news_labeled.csv"
LOCATIONS = DATA / "news_locations.csv"
MODEL = MODELS / "flood_model.pkl"
TEST_IDS = DATA / "test_ids.txt"

KEYWORDS = ["น้ำท่วมบางแสน", "น้ำท่วมแสนสุข", "น้ำท่วมชลบุรี", "น้ำรอระบายบางแสน",
            "ฝนตกหนักชลบุรี", "บางแสน", "น้ำท่วม"]
AREA_WORDS = ["บางแสน", "แสนสุข", "หนองมน", "เขาสามมุข", "วอนนภา"]

DB_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA / 'flood.db'}")
API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")