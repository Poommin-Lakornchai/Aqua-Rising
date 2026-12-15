"""รันงานประจำวัน (ตั้งด้วย cron หรือ Task Scheduler)"""
import os
import subprocess
import sys

from config import MODEL, ROOT

steps = [["collect_news.py"], ["fetch_article.py", "50"], ["clean_data.py"], ["water_data.py"]]
if os.getenv("GISTDA_API_KEY"):
    steps.append(["gistda.py"])
if MODEL.exists():
    steps += [["db.py"], ["alerts.py"]]
for step in steps:
    if subprocess.run([sys.executable, *step], cwd=ROOT).returncode:
        print("ล้มเหลว:", step[0])