import sqlite3
import os
import shutil
from typing import List, Optional, Tuple
from .base_storage import BaseStorage
from models import Student


class SQLiteStorage(BaseStorage):
    def __init__(self, db_path: str = "students.db", backup_enabled: bool = True):
        self.db_path = db_path
        self.backup_enabled = backup_enabled
        self._last_error: Optional[str] = None
        self._skipped_records: int = 0
        self._init_table()

    def _create_backup(self):
        if not self.backup_enabled:
            return
        
        if not os.path.exists(self.db_path):
            return
        
        try:
            backup_path = self.db_path + ".bak"
            shutil.copy2(self.db_path, backup_path)
        except Exception as e:
            print(f"警告：创建备份文件失败: {e}")

    def _validate_record(self, data: tuple) -> Tuple[bool, str]:
        if len(data) != 4:
            return False, f"记录字段数量错误，期望4个，实际{len(data)}个"
        
        student_id, name, age, score = data
        
        if not isinstance(student_id, str) or not student_id.strip():
            return False, "学号必须是非空字符串"
        
        if not isinstance(name, str) or not name.strip():
            return False, "姓名必须是非空字符串"
        
        if not isinstance(age, int) or age <= 0:
            return False, "年龄必须是大于0的整数"
        
        if not isinstance(score, (int, float)) or not (0 <= score <= 100):
            return False, "成绩必须是0-100之间的数字"
        
        return True, ""

    def _init_table(self):
        conn = None
        try:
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
        except sqlite3.Error as e:
            self._last_error = f"初始化数据库表失败: {e}"
            print(f"错误：{self._last_error}")
        finally:
            if conn:
                conn.close()

    def save(self, students: List[Student]) -> bool:
        self._last_error = None
        self._skipped_records = 0
        conn = None
        
        try:
            self._create_backup()
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('DELETE FROM students')
            
            for idx, student in enumerate(students):
                try:
                    record = (student.student_id, student.name, student.age, student.score)
                    is_valid, error_msg = self._validate_record(record)
                    
                    if not is_valid:
                        print(f"警告：第 {idx+1} 条学生数据无效 - {error_msg}，跳过")
                        self._skipped_records += 1
                        continue
                    
                    cursor.execute('''
                        INSERT INTO students (student_id, name, age, score)
                        VALUES (?, ?, ?, ?)
                    ''', record)
                    
                except sqlite3.IntegrityError as e:
                    print(f"警告：第 {idx+1} 条数据存在重复主键: {e}，跳过")
                    self._skipped_records += 1
                except Exception as e:
                    print(f"警告：第 {idx+1} 条数据插入失败: {e}，跳过")
                    self._skipped_records += 1
            
            conn.commit()
            
            if self._skipped_records > 0:
                print(f"注意：保存时跳过了 {self._skipped_records} 条无效记录")
            
            return True
            
        except sqlite3.OperationalError as e:
            self._last_error = f"数据库操作失败: {e}"
            print(f"错误：{self._last_error}")
            return False
        except sqlite3.DatabaseError as e:
            self._last_error = f"数据库错误: {e}"
            print(f"错误：{self._last_error}")
            return False
        except Exception as e:
            self._last_error = f"保存数据时发生未知错误: {e}"
            print(f"错误：{self._last_error}")
            return False
        finally:
            if conn:
                conn.close()

    def load(self) -> List[Student]:
        self._last_error = None
        self._skipped_records = 0
        conn = None
        
        if not os.path.exists(self.db_path):
            return []
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('SELECT student_id, name, age, score FROM students')
            rows = cursor.fetchall()
            
            students = []
            for idx, row in enumerate(rows):
                try:
                    is_valid, error_msg = self._validate_record(row)
                    if not is_valid:
                        print(f"警告：第 {idx+1} 条记录无效 - {error_msg}，跳过")
                        self._skipped_records += 1
                        continue
                    
                    student = Student(
                        student_id=str(row[0]).strip(),
                        name=str(row[1]).strip(),
                        age=int(row[2]),
                        score=float(row[3])
                    )
                    students.append(student)
                    
                except ValueError as e:
                    print(f"警告：第 {idx+1} 条记录转换失败: {e}，跳过")
                    self._skipped_records += 1
                except Exception as e:
                    print(f"警告：第 {idx+1} 条记录处理时发生错误: {e}，跳过")
                    self._skipped_records += 1
            
            if self._skipped_records > 0:
                print(f"注意：加载时跳过了 {self._skipped_records} 条无效/损坏的记录")
            
            return students
            
        except sqlite3.OperationalError as e:
            self._last_error = f"数据库操作失败: {e}"
            print(f"错误：{self._last_error}")
            if "no such table" in str(e).lower():
                print("提示：数据库表不存在，将创建新表")
            return []
        except sqlite3.DatabaseError as e:
            self._last_error = f"数据库错误: {e}"
            print(f"错误：{self._last_error}")
            print("提示：数据库文件可能已损坏，可以尝试从备份恢复")
            return []
        except Exception as e:
            self._last_error = f"加载数据时发生未知错误: {e}"
            print(f"错误：{self._last_error}")
            return []
        finally:
            if conn:
                conn.close()

    def get_last_error(self) -> Optional[str]:
        return self._last_error

    def get_skipped_records(self) -> int:
        return self._skipped_records
