import sqlite3
import os
from typing import List
from .base_storage import BaseStorage
from models import Student


class SQLiteStorage(BaseStorage):
    def __init__(self, db_path: str = "students.db"):
        self.db_path = db_path
        self._init_table()

    def _init_table(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS students (
                student_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                age INTEGER NOT NULL,
                score REAL NOT NULL
            )
        ''')
        conn.commit()
        conn.close()

    def save(self, students: List[Student]) -> bool:
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('DELETE FROM students')
            
            for student in students:
                cursor.execute('''
                    INSERT INTO students (student_id, name, age, score)
                    VALUES (?, ?, ?, ?)
                ''', (student.student_id, student.name, student.age, student.score))
            
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            print(f"保存数据失败: {e}")
            return False

    def load(self) -> List[Student]:
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('SELECT student_id, name, age, score FROM students')
            rows = cursor.fetchall()
            
            students = []
            for row in rows:
                student = Student(
                    student_id=row[0],
                    name=row[1],
                    age=row[2],
                    score=row[3]
                )
                students.append(student)
            
            conn.close()
            return students
        except Exception as e:
            print(f"加载数据失败: {e}")
            return []
