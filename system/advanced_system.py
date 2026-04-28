from typing import List, Optional, Callable, Dict, Any
from models import Student
from storage import BaseStorage, JSONStorage
from rbac import (
    PermissionManager, 
    Permission, 
    User, 
    Role,
    FIELD_PERMISSION_MAP
)
from auditor import AuditLogger, OperationType
from recycle import RecycleBin
from dataio import (
    DataImporter, 
    DataExporter, 
    ImportMode,
    ImportResult, 
    ExportResult,
    auto_detect_format
)


class AdvancedStudentSystem:
    def __init__(self, 
                 storage: Optional[BaseStorage] = None,
                 permission_manager: Optional[PermissionManager] = None,
                 audit_logger: Optional[AuditLogger] = None,
                 recycle_bin: Optional[RecycleBin] = None):
        
        self._students: List[Student] = []
        self._storage = storage if storage else JSONStorage()
        
        self._permission_manager = permission_manager if permission_manager else PermissionManager()
        self._audit_logger = audit_logger if audit_logger else AuditLogger()
        self._recycle_bin = recycle_bin if recycle_bin else RecycleBin()
        
        self._data_importer = DataImporter()
        self._data_exporter = DataExporter()
        
        self._load_data()
    
    def _load_data(self):
        try:
            self._students = self._storage.load()
        except Exception as e:
            print(f"加载数据时发生错误: {e}")
            self._students = []
    
    def _save_data(self) -> bool:
        try:
            return self._storage.save(self._students)
        except Exception as e:
            print(f"保存数据时发生错误: {e}")
            return False
    
    def _get_operator_info(self) -> tuple:
        user = self._permission_manager.get_current_user()
        role = self._permission_manager.get_current_role()
        
        if user:
            operator = user.get_display_name()
        else:
            operator = "anonymous"
        
        if role:
            operator_role = role.name
        else:
            operator_role = "unknown"
        
        return operator, operator_role
    
    def _check_permission(self, permission: Permission) -> bool:
        if not self._permission_manager.has_permission(permission):
            role = self._permission_manager.get_current_role()
            role_name = role.name if role else "unknown"
            print(f"错误：权限不足（角色: {role_name}）")
            return False
        return True
    
    def _filter_student_data(self, student: Student) -> Dict[str, Any]:
        data = student.to_dict()
        return self._permission_manager.filter_student_data(data)
    
    def set_current_user(self, user: Optional[User]):
        self._permission_manager.set_current_user(user)
    
    def get_current_user(self) -> Optional[User]:
        return self._permission_manager.get_current_user()
    
    def get_current_role(self) -> Optional[Role]:
        return self._permission_manager.get_current_role()
    
    def get_permission_manager(self) -> PermissionManager:
        return self._permission_manager
    
    def get_audit_logger(self) -> AuditLogger:
        return self._audit_logger
    
    def get_recycle_bin(self) -> RecycleBin:
        return self._recycle_bin
    
    def add_student(self, student_id: str, name: str, age: int, score: float) -> bool:
        if not self._check_permission(Permission.ADD_STUDENT):
            return False
        
        if student_id is None or not student_id.strip():
            print("错误：学号不能为空")
            return False
        
        if name is None or not name.strip():
            print("错误：姓名不能为空")
            return False
        
        if age is None or age <= 0:
            print("错误：年龄必须大于0")
            return False
        
        if score is None or not (0 <= score <= 100):
            print("错误：成绩必须在0-100之间")
            return False
        
        if self.get_student_by_id(student_id):
            print(f"错误：学号 {student_id} 已存在")
            return False
        
        try:
            student = Student(student_id, name, age, score)
            self._students.append(student)
            
            if self._save_data():
                operator, operator_role = self._get_operator_info()
                self._audit_logger.log_add(
                    operator=operator,
                    operator_role=operator_role,
                    student_id=student_id,
                    student_data=student.to_dict()
                )
                return True
            else:
                self._students.remove(student)
                return False
                
        except ValueError as e:
            print(f"添加学生失败：{e}")
            return False
        except Exception as e:
            print(f"添加学生时发生未知错误：{e}")
            return False
    
    def remove_student(self, student_id: str, reason: str = "") -> bool:
        if not self._check_permission(Permission.DELETE_STUDENT):
            return False
        
        if student_id is None or not student_id.strip():
            print("错误：学号不能为空")
            return False
        
        student = self.get_student_by_id(student_id)
        if not student:
            print(f"错误：学号 {student_id} 不存在")
            return False
        
        operator, operator_role = self._get_operator_info()
        
        recycle_id = self._recycle_bin.add(
            student=student,
            deleted_by=operator,
            deleted_by_role=operator_role,
            reason=reason
        )
        
        if not recycle_id:
            print("错误：无法移到回收站")
            return False
        
        try:
            self._students.remove(student)
            
            if self._save_data():
                self._audit_logger.log_delete(
                    operator=operator,
                    operator_role=operator_role,
                    student_id=student_id,
                    student_data=student.to_dict()
                )
                print(f"成功：学生已移到回收站（可恢复），回收ID: {recycle_id}")
                return True
            else:
                self._recycle_bin.remove(recycle_id)
                self._students.append(student)
                return False
                
        except Exception as e:
            print(f"删除学生时发生错误：{e}")
            self._recycle_bin.remove(recycle_id)
            return False
    
    def hard_delete_student(self, student_id: str) -> bool:
        if not self._check_permission(Permission.PURGE_RECYCLE_BIN):
            return False
        
        student = self.get_student_by_id(student_id)
        if not student:
            print(f"错误：学号 {student_id} 不存在")
            return False
        
        operator, operator_role = self._get_operator_info()
        
        try:
            self._students.remove(student)
            
            if self._save_data():
                self._audit_logger.log_delete(
                    operator=operator,
                    operator_role=operator_role,
                    student_id=student_id,
                    student_data=student.to_dict()
                )
                print("成功：学生已永久删除（不可恢复）")
                return True
            else:
                self._students.append(student)
                return False
                
        except Exception as e:
            print(f"永久删除学生时发生错误：{e}")
            return False
    
    def update_student(self, student_id: str, 
                       name: Optional[str] = None, 
                       age: Optional[int] = None, 
                       score: Optional[float] = None) -> bool:
        
        if student_id is None or not student_id.strip():
            print("错误：学号不能为空")
            return False
        
        student = self.get_student_by_id(student_id)
        if not student:
            print(f"错误：学号 {student_id} 不存在")
            return False
        
        old_data = student.to_dict()
        
        if name is not None:
            if not self._check_permission(Permission.EDIT_STUDENT_NAME):
                return False
            if not name.strip():
                print("错误：姓名不能为空")
                return False
        
        if age is not None:
            if not self._check_permission(Permission.EDIT_STUDENT_AGE):
                return False
            if age <= 0:
                print("错误：年龄必须大于0")
                return False
        
        if score is not None:
            if not self._check_permission(Permission.EDIT_STUDENT_SCORE):
                return False
            if not (0 <= score <= 100):
                print("错误：成绩必须在0-100之间")
                return False
        
        try:
            if name:
                student.name = name
            if age is not None:
                student.age = age
            if score is not None:
                student.score = score
            
            new_data = student.to_dict()
            
            if self._save_data():
                operator, operator_role = self._get_operator_info()
                self._audit_logger.log_update(
                    operator=operator,
                    operator_role=operator_role,
                    student_id=student_id,
                    old_data=old_data,
                    new_data=new_data
                )
                return True
            else:
                return False
                
        except ValueError as e:
            print(f"更新学生失败：{e}")
            return False
        except Exception as e:
            print(f"更新学生时发生未知错误：{e}")
            return False
    
    def restore_student(self, recycle_id: str) -> bool:
        if not self._check_permission(Permission.RESTORE_STUDENT):
            return False
        
        recycled_item = self._recycle_bin.get(recycle_id)
        if not recycled_item:
            print(f"错误：回收站中不存在 ID 为 {recycle_id} 的记录")
            return False
        
        if self.get_student_by_id(recycled_item.student_id):
            print(f"错误：学号 {recycled_item.student_id} 已存在于当前列表中")
            return False
        
        try:
            student = self._recycle_bin.restore(recycle_id)
            if not student:
                print("错误：恢复失败")
                return False
            
            self._students.append(student)
            
            if self._save_data():
                operator, operator_role = self._get_operator_info()
                self._audit_logger.log_restore(
                    operator=operator,
                    operator_role=operator_role,
                    student_id=recycled_item.student_id
                )
                return True
            else:
                self._students.remove(student)
                return False
                
        except Exception as e:
            print(f"恢复学生时发生错误：{e}")
            return False
    
    def get_student_by_id(self, student_id: str) -> Optional[Student]:
        if student_id is None:
            return None
        
        student_id = student_id.strip()
        if not student_id:
            return None
        
        for student in self._students:
            if student.student_id == student_id:
                return student
        return None
    
    def get_all_students(self) -> List[Student]:
        return list(self._students)
    
    def get_filtered_students(self) -> List[Dict[str, Any]]:
        return [self._filter_student_data(s) for s in self._students]
    
    def search_students(self, condition: Callable[[Student], bool]) -> List[Student]:
        if condition is None:
            return []
        
        try:
            return [s for s in self._students if condition(s)]
        except Exception as e:
            print(f"搜索学生时发生错误：{e}")
            return []
    
    def search_by_name(self, name_keyword: str) -> List[Student]:
        if name_keyword is None:
            return []
        
        keyword = name_keyword.lower()
        return self.search_students(lambda s: keyword in s.name.lower())
    
    def search_by_score_range(self, min_score: float, max_score: float) -> List[Student]:
        if min_score is None or max_score is None:
            print("错误：成绩范围参数不能为空")
            return []
        
        if min_score > max_score:
            print(f"错误：最低分({min_score})不能大于最高分({max_score})")
            return []
        
        if min_score < 0 or max_score > 100:
            print("错误：成绩必须在0-100之间")
            return []
        
        return self.search_students(lambda s: min_score <= s.score <= max_score)
    
    def search_by_age_range(self, min_age: int, max_age: int) -> List[Student]:
        if min_age is None or max_age is None:
            print("错误：年龄范围参数不能为空")
            return []
        
        if min_age > max_age:
            print(f"错误：最小年龄({min_age})不能大于最大年龄({max_age})")
            return []
        
        if min_age <= 0:
            print("错误：年龄必须大于0")
            return []
        
        return self.search_students(lambda s: min_age <= s.age <= max_age)
    
    def sort_students(self, key: str, reverse: bool = False) -> List[Student]:
        key_map = {
            "student_id": lambda s: s.student_id,
            "name": lambda s: s.name,
            "age": lambda s: s.age,
            "score": lambda s: s.score
        }
        
        if key not in key_map:
            print(f"错误：不支持的排序字段 {key}")
            return list(self._students)
        
        try:
            return sorted(self._students, key=key_map[key], reverse=reverse)
        except Exception as e:
            print(f"排序时发生错误：{e}")
            return list(self._students)
    
    def get_statistics(self) -> dict:
        if not self._students:
            return {
                "total": 0,
                "average_score": 0.0,
                "pass_rate": 0.0,
                "max_score": 0.0,
                "min_score": 0.0
            }
        
        try:
            total = len(self._students)
            scores = [s.score for s in self._students]
            passed = len([s for s in self._students if s.score >= 60])
            
            return {
                "total": total,
                "average_score": round(sum(scores) / total, 2),
                "pass_rate": round((passed / total) * 100, 2),
                "max_score": max(scores),
                "min_score": min(scores)
            }
        except Exception as e:
            print(f"计算统计信息时发生错误：{e}")
            return {
                "total": 0,
                "average_score": 0.0,
                "pass_rate": 0.0,
                "max_score": 0.0,
                "min_score": 0.0
            }
    
    def get_student_count(self) -> int:
        return len(self._students)
    
    def import_students(self, 
                        file_path: str,
                        mode: ImportMode = ImportMode.APPEND,
                        format_type: Optional[str] = None) -> ImportResult:
        
        if not self._check_permission(Permission.IMPORT_DATA):
            result = ImportResult(success=False)
            result.add_error(0, "权限不足：无法导入数据")
            return result
        
        if format_type is None:
            format_type = auto_detect_format(file_path)
            if format_type is None:
                result = ImportResult(success=False)
                result.add_error(0, f"无法自动识别文件格式: {file_path}")
                return result
        
        if format_type == 'json':
            result = self._data_importer.import_from_json(file_path)
        elif format_type == 'csv':
            result = self._data_importer.import_from_csv(file_path)
        else:
            result = ImportResult(success=False)
            result.add_error(0, f"不支持的格式: {format_type}")
            return result
        
        if not result.success:
            return result
        
        if result.imported_count == 0:
            return result
        
        if mode == ImportMode.OVERWRITE:
            old_students = list(self._students)
            self._students = []
        
        added_count = 0
        for student in result.imported_students:
            existing = self.get_student_by_id(student.student_id)
            
            if existing:
                if mode == ImportMode.UPDATE:
                    old_data = existing.to_dict()
                    existing.name = student.name
                    existing.age = student.age
                    existing.score = student.score
                    
                    operator, operator_role = self._get_operator_info()
                    self._audit_logger.log_update(
                        operator=operator,
                        operator_role=operator_role,
                        student_id=student.student_id,
                        old_data=old_data,
                        new_data=student.to_dict()
                    )
                    added_count += 1
                else:
                    result.add_error(0, f"跳过重复学号: {student.student_id}", student.to_dict())
                    result.imported_count -= 1
                    result.skipped_count += 1
            else:
                self._students.append(student)
                added_count += 1
                
                operator, operator_role = self._get_operator_info()
                self._audit_logger.log_add(
                    operator=operator,
                    operator_role=operator_role,
                    student_id=student.student_id,
                    student_data=student.to_dict()
                )
        
        if self._save_data():
            operator, operator_role = self._get_operator_info()
            self._audit_logger.log_import(
                operator=operator,
                operator_role=operator_role,
                count=added_count,
                source=file_path
            )
            return result
        else:
            if mode == ImportMode.OVERWRITE:
                self._students = old_students
            result.success = False
            return result
    
    def export_students(self,
                        file_path: str,
                        students: Optional[List[Student]] = None,
                        format_type: Optional[str] = None) -> ExportResult:
        
        if not self._check_permission(Permission.EXPORT_DATA):
            return ExportResult(success=False, message="权限不足：无法导出数据")
        
        if students is None:
            students = self._students
        
        if format_type is None:
            format_type = auto_detect_format(file_path)
            if format_type is None:
                format_type = 'json'
        
        if format_type == 'json':
            result = self._data_exporter.export_to_json(students, file_path)
        elif format_type == 'csv':
            result = self._data_exporter.export_to_csv(students, file_path)
        else:
            return ExportResult(success=False, message=f"不支持的格式: {format_type}")
        
        if result.success:
            operator, operator_role = self._get_operator_info()
            self._audit_logger.log_export(
                operator=operator,
                operator_role=operator_role,
                count=result.count,
                destination=file_path
            )
        
        return result
