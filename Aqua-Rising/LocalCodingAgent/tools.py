
from pathlib import Path

# กำหนดโฟลเดอร์โปรเจกต์ที่ Agent สามารถเข้าถึง
PROJECT_DIR = Path.cwd().resolve()

def list_files():
    """แสดงรายการไฟล์ในโปรเจกต์"""

    files = []

    for path in PROJECT_DIR.rglob("*"):
        if "venv" in path.parts or "__pycache__" in path.parts:
            continue

        if path.is_file():
            files.append(str(path.relative_to(PROJECT_DIR)))

    return "\n".join(files)

def read_file(filepath):
    """อ่านเนื้อหาไฟล์"""

    if not filepath or not filepath.strip():
        return "Error: ไม่ได้รับ filepath กรุณาระบุชื่อไฟล์"

    path = (PROJECT_DIR / filepath).resolve()

    if not path.is_relative_to(PROJECT_DIR):
        return "Error: ไม่อนุญาตให้อ่านไฟล์นอกโปรเจกต์"

    if not path.exists():
        return f"Error: ไม่พบไฟล์ {filepath}"

    if not path.is_file():
        return f"Error: {filepath} ไม่ใช่ไฟล์"

    try:
        return path.read_text(encoding="utf-8")
    except Exception as e:
        return f"Error: {e}"

def edit_file(filepath, new_content):
    """แก้ไขเนื้อหาไฟล์ โดยต้องได้รับการยืนยันก่อนบันทึก"""

    if not filepath or not filepath.strip():
        return "Error: ไม่ได้รับ filepath"

    path = (PROJECT_DIR / filepath).resolve()

    # ป้องกันการแก้ไขไฟล์นอกโปรเจกต์
    if not path.is_relative_to(PROJECT_DIR):
        return "Error: ไม่อนุญาตให้แก้ไขไฟล์นอกโปรเจกต์"

    if not path.exists():
        return f"Error: ไม่พบไฟล์ {filepath}"

    if not path.is_file():
        return f"Error: {filepath} ไม่ใช่ไฟล์"

    if not isinstance(new_content, str):
        return "Error: เนื้อหาไฟล์ไม่ถูกต้อง"

    print("\n========== Preview ==========")
    print(f"File: {filepath}")
    print(new_content)
    print("=============================")

    confirm = input("ยืนยันการแก้ไขไฟล์หรือไม่? (y/n): ").strip().lower()

    if confirm != "y":
        return "ยกเลิกการแก้ไขไฟล์"

    try:
        path.write_text(new_content, encoding="utf-8")
        return f"แก้ไขไฟล์ {filepath} สำเร็จ"
    except Exception as e:
        return f"Error: {e}"


# รายการเครื่องมือที่ Agent สามารถเรียกใช้
AVAILABLE_TOOLS = {
    "list_files": list_files,
    "read_file": read_file,
    "edit file": edit_file
}
