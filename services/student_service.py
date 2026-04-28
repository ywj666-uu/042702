from typing import List, Optional, Dict, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime

from models import Student
from storage import BaseStorage, JSONStorage, CSVStorage, SQLiteStorage
from system import AdvancedStudentSystem
from rbac import (
    PermissionManager, 
    Permission, 
    User, 
    Role,
    SYSTEM_ROLES
)
from auditor import AuditLogger, OperationType
from recycle import RecycleBin
from dataio import (
    DataImporter, 
    DataExporter, 
    ImportMode,
    ImportResult,
    ExportResult
)
from core import (
    PermissionDeniedError,
    DataNotFoundError,
    DuplicateKeyError,
    ValidationError,
    OperationCancelledError,
    ImportError as ServiceImportError,
    ExportError as ServiceExportError,
    service_method
)


@dataclass
class StudentDTO:
    student_id: str
    name: str
    age: int
    score: float
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "student_id": self.student_id,
            "name": self.name,
            "age": self.age,
            "score": self.score
        }
    
    @classmethod
    def from_student(cls, student: Student) -> 'StudentDTO':
        return cls(
            student_id=student.student_id,
            name=student.name,
            age=student.age,
            score=student.score
        )
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'StudentDTO':
        return cls(
            student_id=data["student_id"],
            name=data["name"],
            age=data["age"],
            score=data["score"]
        )


@dataclass
class StatisticsDTO:
    total: int
    average_score: float
    pass_rate: float
    max_score: float
    min_score: float
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "total": self.total,
            "average_score": self.average_score,
            "pass_rate": self.pass_rate,
            "max_score": self.max_score,
            "min_score": self.min_score
        }


@dataclass
class RecycledItemDTO:
    recycle_id: str
    student_id: str
    student_data: Dict[str, Any]
    deleted_at: str
    deleted_by: str
    deleted_by_role: str
    delete_reason: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "recycle_id": self.recycle_id,
            "student_id": self.student_id,
            "student_data": self.student_data,
            "deleted_at": self.deleted_at,
            "deleted_by": self.deleted_by,
            "deleted_by_role": self.deleted_by_role,
            "delete_reason": self.delete_reason
        }
    
    @classmethod
    def from_recycled_item(cls, item) -> 'RecycledItemDTO':
        return cls(
            recycle_id=item.recycle_id,
            student_id=item.student_id,
            student_data=item.student_data,
            deleted_at=item.deleted_at,
            deleted_by=item.deleted_by,
            deleted_by_role=item.deleted_by_role,
            delete_reason=item.delete_reason
        )


@dataclass
class AuditLogDTO:
    log_id: str
    timestamp: str
    operation_type: str
    operator: str
    operator_role: str
    target_id: Optional[str]
    details: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "log_id": self.log_id,
            "timestamp": self.timestamp,
            "operation_type": self.operation_type,
            "operator": self.operator,
            "operator_role": self.operator_role,
            "target_id": self.target_id,
            "details": self.details
        }


class StudentService:
    def __init__(self,
                 storage: Optional[BaseStorage] = None,
                 permission_manager: Optional[PermissionManager] = None,
                 audit_logger: Optional[AuditLogger] = None,
                 recycle_bin: Optional[RecycleBin] = None):
        
        self._storage = storage if storage else JSONStorage()
        self._permission_manager = permission_manager if permission_manager else PermissionManager()
        self._audit_logger = audit_logger if audit_logger else AuditLogger()
        self._recycle_bin = recycle_bin if recycle_bin else RecycleBin()
        
        self._system = AdvancedStudentSystem(
            storage=self._storage,
            permission_manager=self._permission_manager,
            audit_logger=self._audit_logger,
            recycle_bin=self._recycle_bin
        )
        
        self._data_importer = DataImporter()
        self._data_exporter = DataExporter()
    
    def _get_operator_info(self) -> Tuple[str, str]:
        user = self._permission_manager.get_current_user()
        role = self._permission_manager.get_current_role()
        
        operator = user.get_display_name() if user else "anonymous"
        operator_role = role.name if role else "unknown"
        
        return operator, operator_role
    
    def set_current_user(self, user: Optional[User]):
        self._permission_manager.set_current_user(user)
        self._system.set_current_user(user)
    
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
    
    @service_method(required_permission="ADD_STUDENT")
    def add_student(self, 
                    student_id: str, 
                    name: str, 
                    age: int, 
                    score: float) -> StudentDTO:
        if not student_id or not student_id.strip():
            raise ValidationError(field="student_id", reason="学号不能为空")
        
        if not name or not name.strip():
            raise ValidationError(field="name", reason="姓名不能为空")
        
        if age <= 0:
            raise ValidationError(field="age", reason="年龄必须大于0")
        
        if not (0 <= score <= 100):
            raise ValidationError(field="score", reason="成绩必须在0-100之间")
        
        if self._system.get_student_by_id(student_id):
            raise DuplicateKeyError(key_name="学号", key_value=student_id)
        
        if not self._system.add_student(student_id, name, age, score):
            raise ValidationError(reason="添加学生失败")
        
        student = self._system.get_student_by_id(student_id)
        return StudentDTO.from_student(student)
    
    @service_method(required_permission="DELETE_STUDENT")
    def remove_student(self, student_id: str, reason: str = "") -> bool:
        if not student_id or not student_id.strip():
            raise ValidationError(field="student_id", reason="学号不能为空")
        
        student = self._system.get_student_by_id(student_id)
        if not student:
            raise DataNotFoundError(entity="学生", entity_id=student_id)
        
        return self._system.remove_student(student_id, reason)
    
    @service_method(required_permission="EDIT_STUDENT_NAME")
    def update_student(self,
                       student_id: str,
                       name: Optional[str] = None,
                       age: Optional[int] = None,
                       score: Optional[float] = None) -> StudentDTO:
        if not student_id or not student_id.strip():
            raise ValidationError(field="student_id", reason="学号不能为空")
        
        student = self._system.get_student_by_id(student_id)
        if not student:
            raise DataNotFoundError(entity="学生", entity_id=student_id)
        
        pm = self._permission_manager
        
        if name is not None:
            if not pm.has_permission(Permission.EDIT_STUDENT_NAME):
                raise PermissionDeniedError(permission="EDIT_STUDENT_NAME")
            if not name.strip():
                raise ValidationError(field="name", reason="姓名不能为空")
        
        if age is not None:
            if not pm.has_permission(Permission.EDIT_STUDENT_AGE):
                raise PermissionDeniedError(permission="EDIT_STUDENT_AGE")
            if age <= 0:
                raise ValidationError(field="age", reason="年龄必须大于0")
        
        if score is not None:
            if not pm.has_permission(Permission.EDIT_STUDENT_SCORE):
                raise PermissionDeniedError(permission="EDIT_STUDENT_SCORE")
            if not (0 <= score <= 100):
                raise ValidationError(field="score", reason="成绩必须在0-100之间")
        
        if not self._system.update_student(student_id, name, age, score):
            raise ValidationError(reason="更新学生失败")
        
        updated = self._system.get_student_by_id(student_id)
        return StudentDTO.from_student(updated)
    
    def get_student(self, student_id: str) -> Optional[StudentDTO]:
        if not student_id or not student_id.strip():
            raise ValidationError(field="student_id", reason="学号不能为空")
        
        student = self._system.get_student_by_id(student_id)
        if not student:
            return None
        
        pm = self._permission_manager
        
        dto = StudentDTO.from_student(student)
        
        if not pm.has_permission(Permission.VIEW_STUDENT_AGE):
            dto.age = -1
        
        if not pm.has_permission(Permission.VIEW_STUDENT_SCORE):
            dto.score = -1.0
        
        return dto
    
    def get_student_or_raise(self, student_id: str) -> StudentDTO:
        dto = self.get_student(student_id)
        if not dto:
            raise DataNotFoundError(entity="学生", entity_id=student_id)
        return dto
    
    def get_all_students(self) -> List[StudentDTO]:
        students = self._system.get_all_students()
        pm = self._permission_manager
        
        dtos = []
        for student in students:
            dto = StudentDTO.from_student(student)
            
            if not pm.has_permission(Permission.VIEW_STUDENT_AGE):
                dto.age = -1
            
            if not pm.has_permission(Permission.VIEW_STUDENT_SCORE):
                dto.score = -1.0
            
            dtos.append(dto)
        
        return dtos
    
    def search_by_name(self, keyword: str) -> List[StudentDTO]:
        if not keyword:
            return []
        
        students = self._system.search_by_name(keyword)
        pm = self._permission_manager
        
        dtos = []
        for student in students:
            dto = StudentDTO.from_student(student)
            
            if not pm.has_permission(Permission.VIEW_STUDENT_AGE):
                dto.age = -1
            
            if not pm.has_permission(Permission.VIEW_STUDENT_SCORE):
                dto.score = -1.0
            
            dtos.append(dto)
        
        return dtos
    
    def search_by_score_range(self, min_score: float, max_score: float) -> List[StudentDTO]:
        if min_score > max_score:
            raise ValidationError(reason="最低分不能大于最高分")
        
        if not self._permission_manager.has_permission(Permission.VIEW_STUDENT_SCORE):
            raise PermissionDeniedError(permission="VIEW_STUDENT_SCORE")
        
        students = self._system.search_by_score_range(min_score, max_score)
        return [StudentDTO.from_student(s) for s in students]
    
    def search_by_age_range(self, min_age: int, max_age: int) -> List[StudentDTO]:
        if min_age > max_age:
            raise ValidationError(reason="最小年龄不能大于最大年龄")
        
        if not self._permission_manager.has_permission(Permission.VIEW_STUDENT_AGE):
            raise PermissionDeniedError(permission="VIEW_STUDENT_AGE")
        
        students = self._system.search_by_age_range(min_age, max_age)
        return [StudentDTO.from_student(s) for s in students]
    
    def sort_students(self, key: str, reverse: bool = False) -> List[StudentDTO]:
        students = self._system.sort_students(key, reverse)
        pm = self._permission_manager
        
        dtos = []
        for student in students:
            dto = StudentDTO.from_student(student)
            
            if not pm.has_permission(Permission.VIEW_STUDENT_AGE):
                dto.age = -1
            
            if not pm.has_permission(Permission.VIEW_STUDENT_SCORE):
                dto.score = -1.0
            
            dtos.append(dto)
        
        return dtos
    
    def get_statistics(self) -> StatisticsDTO:
        stats = self._system.get_statistics()
        return StatisticsDTO(
            total=stats["total"],
            average_score=stats["average_score"],
            pass_rate=stats["pass_rate"],
            max_score=stats["max_score"],
            min_score=stats["min_score"]
        )
    
    def get_student_count(self) -> int:
        return self._system.get_student_count()
    
    @service_method(required_permission="RESTORE_STUDENT")
    def restore_student(self, recycle_id: str) -> bool:
        if not recycle_id or not recycle_id.strip():
            raise ValidationError(field="recycle_id", reason="回收ID不能为空")
        
        item = self._recycle_bin.get(recycle_id)
        if not item:
            raise DataNotFoundError(entity="回收站记录", entity_id=recycle_id)
        
        if self._system.get_student_by_id(item.student_id):
            raise DuplicateKeyError(key_name="学号", key_value=item.student_id)
        
        return self._system.restore_student(recycle_id)
    
    @service_method(required_permission="PURGE_RECYCLE_BIN")
    def purge_recycle_bin(self) -> int:
        count = self._recycle_bin.purge_all()
        
        operator, operator_role = self._get_operator_info()
        self._audit_logger.log_purge(operator, operator_role, count)
        
        return count
    
    def get_recycle_bin_items(self) -> List[RecycledItemDTO]:
        if not self._permission_manager.has_permission(Permission.VIEW_RECYCLE_BIN):
            raise PermissionDeniedError(permission="VIEW_RECYCLE_BIN")
        
        items = self._recycle_bin.get_all()
        return [RecycledItemDTO.from_recycled_item(item) for item in items]
    
    def get_recycle_bin_count(self) -> int:
        return self._recycle_bin.get_count()
    
    @service_method(required_permission="IMPORT_DATA")
    def import_students(self,
                        file_path: str,
                        mode: ImportMode = ImportMode.APPEND) -> ImportResult:
        if not file_path or not file_path.strip():
            raise ValidationError(field="file_path", reason="文件路径不能为空")
        
        result = self._system.import_students(file_path, mode)
        
        if not result.success and result.total_count > 0:
            raise ServiceImportError(
                file_path=file_path,
                reason=f"导入失败: {result.error_count} 条错误"
            )
        
        return result
    
    @service_method(required_permission="EXPORT_DATA")
    def export_students(self,
                        file_path: str,
                        students: Optional[List[StudentDTO]] = None) -> ExportResult:
        if not file_path or not file_path.strip():
            raise ValidationError(field="file_path", reason="文件路径不能为空")
        
        if students:
            student_objects = [
                Student(
                    student_id=dto.student_id,
                    name=dto.name,
                    age=dto.age,
                    score=dto.score
                )
                for dto in students
            ]
        else:
            student_objects = self._system.get_all_students()
        
        result = self._system.export_students(file_path, student_objects)
        
        if not result.success:
            raise ServiceExportError(
                file_path=file_path,
                reason=result.message
            )
        
        return result
    
    @service_method(required_permission="VIEW_AUDIT_LOG")
    def get_audit_logs(self,
                       operation_type: Optional[OperationType] = None,
                       operator: Optional[str] = None,
                       limit: int = 50) -> List[AuditLogDTO]:
        logs = self._audit_logger.get_logs(
            operation_type=operation_type,
            operator=operator,
            limit=limit
        )
        
        dtos = []
        for log in logs:
            dto = AuditLogDTO(
                log_id=log.log_id,
                timestamp=log.timestamp,
                operation_type=log.operation_type,
                operator=log.operator,
                operator_role=log.operator_role,
                target_id=log.target_id,
                details=log.details
            )
            dtos.append(dto)
        
        return dtos
    
    def can_edit_field(self, field: str) -> bool:
        from rbac import EDIT_PERMISSION_MAP
        perm = EDIT_PERMISSION_MAP.get(field)
        if perm is None:
            return False
        return self._permission_manager.has_permission(perm)
    
    def can_view_field(self, field: str) -> bool:
        from rbac import FIELD_PERMISSION_MAP
        perm = FIELD_PERMISSION_MAP.get(field)
        if perm is None:
            return False
        return self._permission_manager.has_permission(perm)
    
    def get_editable_fields(self) -> List[str]:
        return self._permission_manager.get_editable_fields()
    
    def get_visible_fields(self) -> List[str]:
        return self._permission_manager.get_visible_fields()
