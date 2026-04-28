import csv
import os
import shutil
from typing import List, Optional, Tuple
from .base_storage import BaseStorage
from models import Student


class CSVStorage(BaseStorage):
    def __init__(self, file_path: str = "students.csv", backup_enabled: bool = True):
        self.file_path = file_path
        self.backup_enabled = backup_enabled
        self._last_error: Optional[str] = None
        self._skipped_records: int = 0
        self._fieldnames = ["student_id", "name", "age", "score"]

    def _create_backup(self):
        if not self.backup_enabled:
            return
        
        if not os.path.exists(self.file_path):
            return
        
        try:
            backup_path = self.file_path + ".bak"
            shutil.copy2(self.file_path, backup_path)
        except Exception as e:
            print(f"警告：创建备份文件失败: {e}")

    def _validate_record(self, data: dict) -> Tuple[bool, str]:
        if not isinstance(data, dict):
            return False, "记录格式错误"
        
        for field in self._fieldnames:
            if field not in data:
                return False, f"缺少必需字段: {field}"
        
        student_id = data.get("student_id", "")
        if not isinstance(student_id, str) or not student_id.strip():
            return False, "学号必须是非空字符串"
        
        name = data.get("name", "")
        if not isinstance(name, str) or not name.strip():
            return False, "姓名必须是非空字符串"
        
        try:
            age = int(data.get("age", 0))
            if age <= 0:
                return False, "年龄必须大于0"
        except (ValueError, TypeError):
            return False, "年龄必须是有效的整数"
        
        try:
            score = float(data.get("score", -1))
            if not (0 <= score <= 100):
                return False, "成绩必须在0-100之间"
        except (ValueError, TypeError):
            return False, "成绩必须是有效的数字"
        
        return True, ""

    def _parse_record(self, data: dict) -> Optional[Student]:
        try:
            return Student(
                student_id=str(data["student_id"]).strip(),
                name=str(data["name"]).strip(),
                age=int(data["age"]),
                score=float(data["score"])
            )
        except (KeyError, ValueError, TypeError) as e:
            return None

    def save(self, students: List[Student]) -> bool:
        self._last_error = None
        self._skipped_records = 0
        
        try:
            self._create_backup()
            
            valid_records = []
            for idx, student in enumerate(students):
                try:
                    student_data = student.to_dict()
                    is_valid, error_msg = self._validate_record(student_data)
                    if is_valid:
                        valid_records.append(student_data)
                    else:
                        print(f"警告：第 {idx+1} 条学生数据无效 - {error_msg}，跳过")
                        self._skipped_records += 1
                except Exception as e:
                    print(f"警告：第 {idx+1} 条学生数据转换失败: {e}，跳过")
                    self._skipped_records += 1
            
            with open(self.file_path, 'w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=self._fieldnames)
                writer.writeheader()
                for record in valid_records:
                    writer.writerow(record)
            
            if self._skipped_records > 0:
                print(f"注意：保存时跳过了 {self._skipped_records} 条无效记录")
            
            return True
            
        except PermissionError as e:
            self._last_error = f"没有权限写入文件: {e}"
            print(f"错误：{self._last_error}")
            return False
        except IOError as e:
            self._last_error = f"文件写入错误: {e}"
            print(f"错误：{self._last_error}")
            return False
        except Exception as e:
            self._last_error = f"保存数据失败: {e}"
            print(f"错误：{self._last_error}")
            return False

    def load(self) -> List[Student]:
        self._last_error = None
        self._skipped_records = 0
        
        if not os.path.exists(self.file_path):
            return []
        
        try:
            students = []
            
            with open(self.file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            
            if not content:
                print(f"警告：文件 {self.file_path} 为空")
                return []
            
            with open(self.file_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                if reader.fieldnames is None:
                    print(f"警告：CSV 文件缺少表头行")
                    return []
                
                for field in self._fieldnames:
                    if field not in reader.fieldnames:
                        print(f"警告：CSV 文件缺少必需字段: {field}")
                
                for idx, row in enumerate(reader, start=2):
                    try:
                        is_valid, error_msg = self._validate_record(row)
                        if not is_valid:
                            print(f"警告：第 {idx} 行数据无效 - {error_msg}，跳过")
                            self._skipped_records += 1
                            continue
                        
                        student = self._parse_record(row)
                        if student:
                            students.append(student)
                        else:
                            print(f"警告：第 {idx} 行数据转换失败，跳过")
                            self._skipped_records += 1
                            
                    except Exception as e:
                        print(f"警告：第 {idx} 行处理时发生错误: {e}，跳过")
                        self._skipped_records += 1
            
            if self._skipped_records > 0:
                print(f"注意：加载时跳过了 {self._skipped_records} 条无效/损坏的记录")
            
            return students
            
        except csv.Error as e:
            self._last_error = f"CSV 解析错误: {e}"
            print(f"错误：{self._last_error}")
            print("提示：数据文件可能已损坏，可以尝试手动修复或从备份恢复")
            return []
        except PermissionError as e:
            self._last_error = f"没有权限读取文件: {e}"
            print(f"错误：{self._last_error}")
            return []
        except IOError as e:
            self._last_error = f"文件读取错误: {e}"
            print(f"错误：{self._last_error}")
            return []
        except Exception as e:
            self._last_error = f"加载数据时发生未知错误: {e}"
            print(f"错误：{self._last_error}")
            return []

    def get_last_error(self) -> Optional[str]:
        return self._last_error

    def get_skipped_records(self) -> int:
        return self._skipped_records
