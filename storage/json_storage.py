import json
import os
import shutil
from typing import List, Optional, Tuple
from .base_storage import BaseStorage
from models import Student


class JSONStorage(BaseStorage):
    def __init__(self, file_path: str = "students.json", backup_enabled: bool = True):
        self.file_path = file_path
        self.backup_enabled = backup_enabled
        self._last_error: Optional[str] = None
        self._skipped_records: int = 0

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
        required_fields = ["student_id", "name", "age", "score"]
        
        for field in required_fields:
            if field not in data:
                return False, f"缺少必需字段: {field}"
        
        if not isinstance(data["student_id"], str) or not data["student_id"].strip():
            return False, "学号必须是非空字符串"
        
        if not isinstance(data["name"], str) or not data["name"].strip():
            return False, "姓名必须是非空字符串"
        
        if not isinstance(data["age"], int) or data["age"] <= 0:
            return False, "年龄必须是大于0的整数"
        
        if not isinstance(data["score"], (int, float)) or not (0 <= data["score"] <= 100):
            return False, "成绩必须是0-100之间的数字"
        
        return True, ""

    def save(self, students: List[Student]) -> bool:
        self._last_error = None
        self._skipped_records = 0
        
        try:
            self._create_backup()
            
            data = []
            for student in students:
                try:
                    student_data = student.to_dict()
                    is_valid, error_msg = self._validate_record(student_data)
                    if is_valid:
                        data.append(student_data)
                    else:
                        print(f"警告：跳过无效的学生数据 - {error_msg}")
                        self._skipped_records += 1
                except Exception as e:
                    print(f"警告：转换学生数据失败: {e}")
                    self._skipped_records += 1
            
            with open(self.file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
            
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
            with open(self.file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            
            if not content:
                print(f"警告：文件 {self.file_path} 为空")
                return []
            
            data = json.loads(content)
            
            if not isinstance(data, list):
                print(f"警告：JSON 数据格式错误，期望列表，实际为 {type(data)}")
                return []
            
            students = []
            for idx, item in enumerate(data):
                try:
                    if not isinstance(item, dict):
                        print(f"警告：第 {idx+1} 条记录格式错误，跳过")
                        self._skipped_records += 1
                        continue
                    
                    is_valid, error_msg = self._validate_record(item)
                    if not is_valid:
                        print(f"警告：第 {idx+1} 条记录无效 - {error_msg}，跳过")
                        self._skipped_records += 1
                        continue
                    
                    student = Student.from_dict(item)
                    students.append(student)
                    
                except ValueError as e:
                    print(f"警告：第 {idx+1} 条记录转换失败: {e}，跳过")
                    self._skipped_records += 1
                except Exception as e:
                    print(f"警告：第 {idx+1} 条记录处理时发生未知错误: {e}，跳过")
                    self._skipped_records += 1
            
            if self._skipped_records > 0:
                print(f"注意：加载时跳过了 {self._skipped_records} 条无效/损坏的记录")
            
            return students
            
        except json.JSONDecodeError as e:
            self._last_error = f"JSON 解析错误: {e}"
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
