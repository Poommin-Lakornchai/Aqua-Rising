
import requests
from pathlib import Path

# เชื่อมต่อ Ollama
url = "http://localhost:11434/api/chat"

# เลือกไฟล์ที่ต้องการให้ AI อ่าน
file_path = Path("test_ollama.py")

# อ่านเนื้อหาไฟล์
if not file_path.exists():
    print("ไม่พบไฟล์:", file_path)
    exit()

content = file_path.read_text(encoding="utf-8")

# ส่งเนื้อหาให้ Qwen วิเคราะห์
data = {
    "model": "qwen2.5-coder:7b",
    "messages": [
        {
            "role": "user",
            "content": f"""
ช่วยวิเคราะห์ Python Code นี้
อธิบายว่าไฟล์นี้ทำหน้าที่อะไร

เนื้อหาไฟล์:
{content}
"""
        }
    ],
    "stream": False
}

response = requests.post(url, json=data, timeout=300)
response.raise_for_status()

result = response.json()

print("\n===== QWEN ANALYSIS =====\n")
print(result["message"]["content"])
