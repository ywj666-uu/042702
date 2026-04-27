import csv
import os
from typing import List
from .base_storage import BaseStorage
from models import Student


class CSVStorage(BaseStorage):
    def __init__(self, file_path: str = "students.csv"):
        self.file_path = file_path

    def save(self, students: List[Student]) -> bool:
        try:
            with open(self.file_path, 'w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=["student_id", "name", "age", "score"])
                writer.writeheader()
                for student in students:
                    writer.writerow(student.to_dict())
            return True
        except Exception as e:
            print(f"保存数据失败: {e}")
            return False

    def load(self) -> List[Student]:
        if not os.path.exists(self.file_path):
            return []
        
        try:
            students = []
            with open(self.file_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    student = Student(
                        student_id=row["student_id"],
                        name=row["name"],
                        age=int(row["age"]),
                        score=float(row["score"])
                    )
                    students.append(student)
            return students
        except Exception as e:
            print(f"加载数据失败: {e}")
            return []
