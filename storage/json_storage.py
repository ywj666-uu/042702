import json
import os
from typing import List
from .base_storage import BaseStorage
from models import Student


class JSONStorage(BaseStorage):
    def __init__(self, file_path: str = "students.json"):
        self.file_path = file_path

    def save(self, students: List[Student]) -> bool:
        try:
            data = [student.to_dict() for student in students]
            with open(self.file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
            return True
        except Exception as e:
            print(f"保存数据失败: {e}")
            return False

    def load(self) -> List[Student]:
        if not os.path.exists(self.file_path):
            return []
        
        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return [Student.from_dict(item) for item in data]
        except Exception as e:
            print(f"加载数据失败: {e}")
            return []
