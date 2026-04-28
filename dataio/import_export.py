import json
import csv
import os
from enum import Enum
from typing import List, Optional, Dict, Any, Callable, Tuple
from dataclasses import dataclass, field

from models import Student


class ImportMode(Enum):
    APPEND = "append"
    OVERWRITE = "overwrite"
    UPDATE = "update"


@dataclass
class ImportResult:
    success: bool
    total_count: int = 0
    imported_count: int = 0
    skipped_count: int = 0
    error_count: int = 0
    errors: List[Dict[str, Any]] = field(default_factory=list)
    imported_students: List[Student] = field(default_factory=list)
    
    def add_error(self, row: int, message: str, data: Optional[Dict] = None):
        self.errors.append({
            "row": row,
            "message": message,
            "data": data
        })
        self.error_count += 1


@dataclass
class ExportResult:
    success: bool
    count: int = 0
    file_path: str = ""
    message: str = ""


class DataImporter:
    REQUIRED_FIELDS = ["student_id", "name", "age", "score"]
    
    def __init__(self):
        pass
    
    def _validate_student_data(self, data: Dict[str, Any], row_num: int) -> Tuple[bool, Optional[str]]:
        for field in self.REQUIRED_FIELDS:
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
        
        return True, None
    
    def _create_student(self, data: Dict[str, Any]) -> Student:
        return Student(
            student_id=str(data["student_id"]).strip(),
            name=str(data["name"]).strip(),
            age=int(data["age"]),
            score=float(data["score"])
        )
    
    def import_from_json(self, file_path: str) -> ImportResult:
        result = ImportResult(success=False)
        
        if not os.path.exists(file_path):
            result.add_error(0, f"文件不存在: {file_path}")
            return result
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if not content:
                    result.add_error(0, "文件为空")
                    return result
                
                data = json.loads(content)
        except json.JSONDecodeError as e:
            result.add_error(0, f"JSON 格式错误: {e}")
            return result
        except Exception as e:
            result.add_error(0, f"读取文件失败: {e}")
            return result
        
        if not isinstance(data, list):
            result.add_error(0, "JSON 数据必须是数组格式")
            return result
        
        result.total_count = len(data)
        
        for idx, item in enumerate(data):
            row_num = idx + 1
            
            if not isinstance(item, dict):
                result.add_error(row_num, "数据格式错误，必须是对象", item)
                result.skipped_count += 1
                continue
            
            is_valid, error_msg = self._validate_student_data(item, row_num)
            if not is_valid:
                result.add_error(row_num, error_msg, item)
                result.skipped_count += 1
                continue
            
            try:
                student = self._create_student(item)
                result.imported_students.append(student)
                result.imported_count += 1
            except Exception as e:
                result.add_error(row_num, f"创建学生对象失败: {e}", item)
                result.skipped_count += 1
        
        result.success = result.imported_count > 0 or result.total_count == 0
        return result
    
    def import_from_csv(self, file_path: str) -> ImportResult:
        result = ImportResult(success=False)
        
        if not os.path.exists(file_path):
            result.add_error(0, f"文件不存在: {file_path}")
            return result
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                if reader.fieldnames is None:
                    result.add_error(1, "CSV 文件缺少表头行")
                    return result
                
                missing_fields = [f for f in self.REQUIRED_FIELDS if f not in reader.fieldnames]
                if missing_fields:
                    result.add_error(1, f"表头缺少必需字段: {', '.join(missing_fields)}")
                    return result
                
                rows = list(reader)
                
        except csv.Error as e:
            result.add_error(0, f"CSV 格式错误: {e}")
            return result
        except Exception as e:
            result.add_error(0, f"读取文件失败: {e}")
            return result
        
        result.total_count = len(rows)
        
        for idx, row in enumerate(rows):
            row_num = idx + 2
            
            is_valid, error_msg = self._validate_student_data(row, row_num)
            if not is_valid:
                result.add_error(row_num, error_msg, dict(row))
                result.skipped_count += 1
                continue
            
            try:
                student = self._create_student(row)
                result.imported_students.append(student)
                result.imported_count += 1
            except Exception as e:
                result.add_error(row_num, f"创建学生对象失败: {e}", dict(row))
                result.skipped_count += 1
        
        result.success = result.imported_count > 0 or result.total_count == 0
        return result


class DataExporter:
    def __init__(self):
        pass
    
    def export_to_json(self, 
                       students: List[Student], 
                       file_path: str,
                       indent: int = 2) -> ExportResult:
        result = ExportResult(success=False)
        
        try:
            data = [student.to_dict() for student in students]
            
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=indent)
            
            result.success = True
            result.count = len(students)
            result.file_path = file_path
            result.message = f"成功导出 {len(students)} 条记录"
            
        except Exception as e:
            result.message = f"导出失败: {e}"
        
        return result
    
    def export_to_csv(self,
                      students: List[Student],
                      file_path: str) -> ExportResult:
        result = ExportResult(success=False)
        
        fieldnames = ["student_id", "name", "age", "score"]
        
        try:
            with open(file_path, 'w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                
                for student in students:
                    writer.writerow(student.to_dict())
            
            result.success = True
            result.count = len(students)
            result.file_path = file_path
            result.message = f"成功导出 {len(students)} 条记录"
            
        except Exception as e:
            result.message = f"导出失败: {e}"
        
        return result


def auto_detect_format(file_path: str) -> Optional[str]:
    ext = os.path.splitext(file_path)[1].lower()
    
    if ext == '.json':
        return 'json'
    elif ext == '.csv':
        return 'csv'
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            first_char = f.read(1)
            if first_char == '[' or first_char == '{':
                return 'json'
    except:
        pass
    
    return None
