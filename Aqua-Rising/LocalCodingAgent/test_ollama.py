
import requests

url = "http://localhost:11434/api/chat"

data = {
    "model": "qwen2.5-coder:7b",
    "messages": [
        {
            "role": "user",
            "content": "สวัสดี ช่วยแนะนำตัวเองสั้น ๆ หน่อย"
        }
    ],
    "stream": False
}

response = requests.post(url, json=data)

if response.status_code == 200:
    result = response.json()
    print("Qwen ตอบกลับ:")
    print(result["message"]["content"])
else:
    print("เกิดข้อผิดพลาด:", response.text)
