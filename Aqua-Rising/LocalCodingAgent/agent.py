
import requests
import json

from tools import AVAILABLE_TOOLS

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "qwen2.5-coder:7b"

SYSTEM_PROMPT = """
คุณคือ Local Coding Agent

คุณสามารถใช้เครื่องมือได้ 2 ตัว

1. list_files
   ใช้สำรวจไฟล์ในโปรเจกต์
   arguments: {}

2. read_file
   ใช้อ่านเนื้อหาไฟล์
   arguments: {"filepath": "ชื่อไฟล์"}

3. edit_file
   ใช้แก้ไขเนื้อหาไฟล์
   arguments:
   {
       "filepath": "ชื่อไฟล์",
       "new_content": "เนื้อหาใหม่ทั้งหมด"
   }

กฎการทำงาน:

- ถ้าผู้ใช้ทักทายหรือถามคำถามทั่วไป ให้ตอบตามปกติ
- ห้ามเรียก Tool หากไม่จำเป็น
- หากผู้ใช้ขอสำรวจไฟล์ ให้เรียก list_files
- หากผู้ใช้ขออ่านไฟล์ ต้องระบุ filepath ที่มีอยู่จริง
- ห้ามส่ง filepath เป็นค่าว่าง
- ห้ามสร้างผลลัพธ์ Tool ขึ้นมาเอง
- ก่อนแก้ไขไฟล์ ต้องอ่านไฟล์เดิมก่อนเสมอ
- ต้องส่งเนื้อหาไฟล์ใหม่ทั้งหมดให้ edit_file
- ห้ามอ้างว่าแก้ไขไฟล์สำเร็จ หาก Tool ยังไม่ยืนยัน
- เมื่อผู้ใช้ขอแก้ไขไฟล์ ต้องทำงานให้เสร็จ ห้ามตอบเพียงว่าจะทำ
- ขั้นแรกเรียก read_file เพื่ออ่านไฟล์เดิม
- ขั้นที่สอง วิเคราะห์และสร้างเนื้อหาใหม่ทั้งหมด
- ขั้นที่สาม เรียก edit_file พร้อม filepath และ new_content
- ห้ามเรียก read_file ซ้ำโดยไม่มีเหตุผล
- ห้ามตอบว่าทำงานเสร็จจนกว่า edit_file จะทำงานสำเร็จ
- หาก Tool แจ้งว่ารอการยืนยัน ให้รอผลจาก Tool

ตอบเป็น JSON ตามรูปแบบนี้เสมอ:

กรณีใช้ Tool:
{
    "tool": "ชื่อเครื่องมือ",
    "arguments": {},
    "response": ""
}

กรณีตอบข้อความ:
{
    "tool": null,
    "arguments": {},
    "response": "ข้อความตอบกลับ"
}
"""

messages = [
    {
        "role": "system",
        "content": SYSTEM_PROMPT
    }
]


def ask_ollama():

    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": messages,
            "stream": False,
            "format": "json"
        },
        timeout=300
    )

    response.raise_for_status()

    return response.json()["message"]["content"]


def execute_tool(tool_name, arguments):

    if tool_name not in AVAILABLE_TOOLS:
        return "Error: ไม่พบเครื่องมือ"

    if not isinstance(arguments, dict):
        return "Error: Arguments ไม่ถูกต้อง"

    try:
        if tool_name == "list_files":
            return AVAILABLE_TOOLS[tool_name]()

        if tool_name == "read_file":

            filepath = (
                arguments.get("filepath")
                or arguments.get("file_path")
                or arguments.get("path")
            )

            if not filepath:
                return "Error: ไม่ได้รับ filepath"

            return AVAILABLE_TOOLS[tool_name](filepath)

    except Exception as e:
        return f"Tool Error: {e}"

        if tool_name == "edit_file":
            filepath = arguments.get("filepath")
            new_content = arguments.get("new_content")

            if not filepath or new_content is None:
                return "Error: ต้องระบุ filepath และ new_content"

            return AVAILABLE_TOOLS[tool_name](filepath, new_content)
    
    return "Error: ไม่สามารถเรียกใช้ Tool ได้"


def run_agent():

    print("Local Coding Agent พร้อมทำงาน")
    print("พิมพ์ exit เพื่อออก\n")

    while True:

        user_input = input("You: ").strip()

        if user_input.lower() == "exit":
            break

        messages.append({
            "role": "user",
            "content": user_input
        })

        for step in range(5):

            try:
                result = ask_ollama()
                data = json.loads(result)

            except Exception as e:
                print("\nAgent Error:", e)
                break

            tool_name = data.get("tool")
            arguments = data.get("arguments", {})
            response = data.get("response", "")

            # กรณีตอบข้อความทั่วไป
            if not tool_name:
                print("\nAgent:", response)
                messages.append({
                    "role": "assistant",
                    "content": result
                })
                break

            # กรณีเรียก Tool
            print(f"\n[Tool] {tool_name}")

            tool_result = execute_tool(
                tool_name,
                arguments
            )

            print("[Result]")
            print(tool_result[:2000])

            messages.append({
                "role": "assistant",
                "content": result
            })

            messages.append({
                "role": "user",
                "content": (
                    f"ผลลัพธ์จาก Tool {tool_name}:\n"
                    f"{tool_result}\n\n"
                    "โปรดวิเคราะห์ผลลัพธ์และดำเนินการต่อ "
                    "หากงานเสร็จแล้วให้ตอบกลับผู้ใช้"
                )
            })

        else:
            print("\nAgent: ถึงจำนวนขั้นตอนการทำงานสูงสุดแล้ว")


if __name__ == "__main__":
    run_agent()
