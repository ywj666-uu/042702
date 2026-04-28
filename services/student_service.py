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
    ExportError as ServiceExportError
)
from policy import (
    RBACPermissionPolicy,
    PermissionContext,
    PermissionResult,
    ActionType,
    require_permission,
    require_action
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
    """
    学生服务层
    
    职责：
    1. 接收原始请求数据
    2. 使用 Policy 层进行权限校验（权限不足抛出 PermissionDeniedError）
    3. 数据验证（验证失败抛出 ValidationError）
    4. 执行业务逻辑
    5. 返回数据传输对象（DTO）
    
    注意：
    - Controller 层不应该有任何权限校验逻辑
    - 所有权限校验下沉到 Policy 层，Service 层统一调用
    """
    
    def __init__(self,
                 storage: Optional[BaseStorage] = None,
                 permission_manager: Optional[PermissionManager] = None,
                 permission_policy: Optional[RBACPermissionPolicy] = None,
                 audit_logger: Optional[AuditLogger] = None,
                 recycle_bin: Optional[RecycleBin] = None):
        
        self._storage = storage if storage else JSONStorage()
        self._permission_manager = permission_manager if permission_manager else PermissionManager()
        
        if permission_policy:
            self._permission_policy = permission_policy
        else:
            self._permission_policy = RBACPermissionPolicy(self._permission_manager)
        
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
    
    def _require_permission(self, permission: Permission) -> None:
        """
        统一权限检查方法
        
        权限不足时抛出 PermissionDeniedError
        
        Args:
            permission: 需要检查的权限
        """
        result = self._permission_policy.check_permission(permission)
        result.raise_if_denied()
    
    def _require_action(self, action: ActionType, target_id: Optional[str] = None) -> None:
        """
        统一操作权限检查方法
        
        Args:
            action: 操作类型
            target_id: 目标ID
        """
        context = PermissionContext(action=action, target_id=target_id)
        result = self._permission_policy.check(context)
        result.raise_if_denied()
    
    def _validate_student_data(self,
                                student_id: Optional[str] = None,
                                name: Optional[str] = None,
                                age: Optional[int] = None,
                                score: Optional[float] = None,
                                check_duplicate: bool = False) -> None:
        """
        统一数据验证方法
        
        验证失败时抛出 ValidationError
        
        Args:
            student_id: 学号
            name: 姓名
            age: 年龄
            score: 成绩
            check_duplicate: 是否检查学号重复
        """
        if student_id is not None:
            if not student_id or not student_id.strip():
                raise ValidationError(field="student_id", reason="学号不能为空")
            
            if check_duplicate:
                if self._system.get_student_by_id(student_id):
                    raise DuplicateKeyError(key_name="学号", key_value=student_id)
        
        if name is not None:
            if not name or not name.strip():
                raise ValidationError(field="name", reason="姓名不能为空")
        
        if age is not None:
            if age <= 0:
                raise ValidationError(field="age", reason="年龄必须大于0")
        
        if score is not None:
            if not (0 <= score <= 100):
                raise ValidationError(field="score", reason="成绩必须在0-100之间")
    
    def set_current_user(self, user: Optional[User]):
        self._permission_manager.set_current_user(user)
        self._system.set_current_user(user)
    
    def get_current_user(self) -> Optional[User]:
        return self._permission_manager.get_current_user()
    
    def get_current_role(self) -> Optional[Role]:
        return self._permission_manager.get_current_role()
    
    def get_permission_manager(self) -> PermissionManager:
        return self._permission_manager
    
    def get_permission_policy(self) -> RBACPermissionPolicy:
        return self._permission_policy
    
    def get_audit_logger(self) -> AuditLogger:
        return self._audit_logger
    
    def get_recycle_bin(self) -> RecycleBin:
        return self._recycle_bin
    
    def add_student(self, 
                    student_id: str, 
                    name: str, 
                    age: int, 
                    score: float) -> StudentDTO:
        """
        添加学生
        
        Controller 层只需传递原始参数，权限校验和数据验证完全下沉到这里
        
        Args:
            student_id: 学号
            name: 姓名
            age: 年龄
            score: 成绩
            
        Returns:
            StudentDTO: 添加成功的学生数据
            
        Raises:
            PermissionDeniedError: 权限不足
            ValidationError: 数据验证失败
            DuplicateKeyError: 学号重复
        """
        self._require_action(ActionType.ADD, target_id=student_id)
        
        self._validate_student_data(
            student_id=student_id,
            name=name,
            age=age,
            score=score,
            check_duplicate=True
        )
        
        if not self._system.add_student(student_id, name, age, score):
            raise ValidationError(reason="添加学生失败")
        
        student = self._system.get_student_by_id(student_id)
        return StudentDTO.from_student(student)
    
    def remove_student(self, student_id: str, reason: str = "") -> bool:
        """
        删除学生（移到回收站）
        
        Args:
            student_id: 学号
            reason: 删除原因
            
        Returns:
            bool: 是否成功
            
        Raises:
            PermissionDeniedError: 权限不足
            ValidationError: 学号为空
            DataNotFoundError: 学生不存在
        """
        self._require_action(ActionType.DELETE, target_id=student_id)
        
        self._validate_student_data(student_id=student_id)
        
        student = self._system.get_student_by_id(student_id)
        if not student:
            raise DataNotFoundError(entity="学生", entity_id=student_id)
        
        return self._system.remove_student(student_id, reason)
    
    def update_student(self,
                       student_id: str,
                       name: Optional[str] = None,
                       age: Optional[int] = None,
                       score: Optional[float] = None) -> StudentDTO:
        """
        更新学生信息
        
        注意：使用 Policy 层进行字段级权限检查
        
        Args:
            student_id: 学号
            name: 新姓名（None 表示不修改）
            age: 新年龄（None 表示不修改）
            score: 新成绩（None 表示不修改）
            
        Returns:
            StudentDTO: 更新后的学生数据
            
        Raises:
            PermissionDeniedError: 权限不足
            ValidationError: 数据验证失败
            DataNotFoundError: 学生不存在
        """
        self._require_action(ActionType.UPDATE, target_id=student_id)
        
        self._validate_student_data(student_id=student_id)
        
        student = self._system.get_student_by_id(student_id)
        if not student:
            raise DataNotFoundError(entity="学生", entity_id=student_id)
        
        if name is not None:
            result = self._permission_policy.can_edit_field("name")
            result.raise_if_denied()
            self._validate_student_data(name=name)
        
        if age is not None:
            result = self._permission_policy.can_edit_field("age")
            result.raise_if_denied()
            self._validate_student_data(age=age)
        
        if score is not None:
            result = self._permission_policy.can_edit_field("score")
            result.raise_if_denied()
            self._validate_student_data(score=score)
        
        if not self._system.update_student(student_id, name, age, score):
            raise ValidationError(reason="更新学生失败")
        
        updated = self._system.get_student_by_id(student_id)
        return StudentDTO.from_student(updated)
    
    def get_student(self, student_id: str) -> Optional[StudentDTO]:
        """
        获取学生信息
        
        根据权限自动过滤敏感字段
        
        Args:
            student_id: 学号
            
        Returns:
            Optional[StudentDTO]: 学生数据，不存在返回 None
            
        Raises:
            ValidationError: 学号为空
        """
        self._validate_student_data(student_id=student_id)
        
        student = self._system.get_student_by_id(student_id)
        if not student:
            return None
        
        return self._filter_student_dto(student)
    
    def _filter_student_dto(self, student: Student) -> StudentDTO:
        """
        根据权限过滤学生数据
        
        敏感字段（年龄、成绩）根据权限决定是否可见
        """
        dto = StudentDTO.from_student(student)
        
        if not self._permission_policy.can_view_field("age").allowed:
            dto.age = -1
        
        if not self._permission_policy.can_view_field("score").allowed:
            dto.score = -1.0
        
        return dto
    
    def get_student_or_raise(self, student_id: str) -> StudentDTO:
        """
        获取学生信息，不存在则抛出异常
        
        Args:
            student_id: 学号
            
        Returns:
            StudentDTO: 学生数据
            
        Raises:
            DataNotFoundError: 学生不存在
        """
        dto = self.get_student(student_id)
        if not dto:
            raise DataNotFoundError(entity="学生", entity_id=student_id)
        return dto
    
    def get_all_students(self) -> List[StudentDTO]:
        """
        获取所有学生
        
        根据权限自动过滤敏感字段
        
        Returns:
            List[StudentDTO]: 学生列表
        """
        students = self._system.get_all_students()
        return [self._filter_student_dto(s) for s in students]
    
    def search_by_name(self, keyword: str) -> List[StudentDTO]:
        """
        按姓名模糊搜索
        
        Args:
            keyword: 关键词
            
        Returns:
            List[StudentDTO]: 匹配的学生列表
        """
        if not keyword:
            return []
        
        students = self._system.search_by_name(keyword)
        return [self._filter_student_dto(s) for s in students]
    
    def search_by_score_range(self, min_score: float, max_score: float) -> List[StudentDTO]:
        """
        按成绩范围搜索
        
        需要查看成绩权限
        
        Args:
            min_score: 最低分
            max_score: 最高分
            
        Returns:
            List[StudentDTO]: 匹配的学生列表
            
        Raises:
            PermissionDeniedError: 无查看成绩权限
            ValidationError: 范围无效
        """
        if min_score > max_score:
            raise ValidationError(reason="最低分不能大于最高分")
        
        self._require_permission(Permission.VIEW_STUDENT_SCORE)
        
        students = self._system.search_by_score_range(min_score, max_score)
        return [StudentDTO.from_student(s) for s in students]
    
    def search_by_age_range(self, min_age: int, max_age: int) -> List[StudentDTO]:
        """
        按年龄范围搜索
        
        需要查看年龄权限
        
        Args:
            min_age: 最小年龄
            max_age: 最大年龄
            
        Returns:
            List[StudentDTO]: 匹配的学生列表
            
        Raises:
            PermissionDeniedError: 无查看年龄权限
            ValidationError: 范围无效
        """
        if min_age > max_age:
            raise ValidationError(reason="最小年龄不能大于最大年龄")
        
        self._require_permission(Permission.VIEW_STUDENT_AGE)
        
        students = self._system.search_by_age_range(min_age, max_age)
        return [StudentDTO.from_student(s) for s in students]
    
    def sort_students(self, key: str, reverse: bool = False) -> List[StudentDTO]:
        """
        排序学生
        
        Args:
            key: 排序字段
            reverse: 是否降序
            
        Returns:
            List[StudentDTO]: 排序后的学生列表
        """
        students = self._system.sort_students(key, reverse)
        return [self._filter_student_dto(s) for s in students]
    
    def get_statistics(self) -> StatisticsDTO:
        """
        获取统计信息
        
        Returns:
            StatisticsDTO: 统计数据
        """
        stats = self._system.get_statistics()
        return StatisticsDTO(
            total=stats["total"],
            average_score=stats["average_score"],
            pass_rate=stats["pass_rate"],
            max_score=stats["max_score"],
            min_score=stats["min_score"]
        )
    
    def get_student_count(self) -> int:
        """
        获取学生数量
        
        Returns:
            int: 学生数量
        """
        return self._system.get_student_count()
    
    def restore_student(self, recycle_id: str) -> bool:
        """
        从回收站恢复学生
        
        Args:
            recycle_id: 回收ID
            
        Returns:
            bool: 是否成功
            
        Raises:
            PermissionDeniedError: 权限不足
            ValidationError: 回收ID为空
            DataNotFoundError: 回收站记录不存在
            DuplicateKeyError: 学号已存在
        """
        self._require_action(ActionType.RESTORE, target_id=recycle_id)
        
        if not recycle_id or not recycle_id.strip():
            raise ValidationError(field="recycle_id", reason="回收ID不能为空")
        
        item = self._recycle_bin.get(recycle_id)
        if not item:
            raise DataNotFoundError(entity="回收站记录", entity_id=recycle_id)
        
        if self._system.get_student_by_id(item.student_id):
            raise DuplicateKeyError(key_name="学号", key_value=item.student_id)
        
        return self._system.restore_student(recycle_id)
    
    def purge_recycle_bin(self) -> int:
        """
        清空回收站
        
        Returns:
            int: 永久删除的记录数
            
        Raises:
            PermissionDeniedError: 权限不足
        """
        self._require_action(ActionType.PURGE)
        
        count = self._recycle_bin.purge_all()
        
        operator, operator_role = self._get_operator_info()
        self._audit_logger.log_purge(operator, operator_role, count)
        
        return count
    
    def get_recycle_bin_items(self) -> List[RecycledItemDTO]:
        """
        获取回收站所有记录
        
        Returns:
            List[RecycledItemDTO]: 回收站记录列表
            
        Raises:
            PermissionDeniedError: 权限不足
        """
        self._require_action(ActionType.VIEW_RECYCLE_BIN)
        
        items = self._recycle_bin.get_all()
        return [RecycledItemDTO.from_recycled_item(item) for item in items]
    
    def get_recycle_bin_count(self) -> int:
        """
        获取回收站记录数
        
        Returns:
            int: 记录数
        """
        return self._recycle_bin.get_count()
    
    def import_students(self,
                        file_path: str,
                        mode: ImportMode = ImportMode.APPEND) -> ImportResult:
        """
        导入学生数据
        
        Args:
            file_path: 文件路径
            mode: 导入模式
            
        Returns:
            ImportResult: 导入结果
            
        Raises:
            PermissionDeniedError: 权限不足
            ValidationError: 文件路径为空
            ServiceImportError: 导入失败
        """
        self._require_action(ActionType.IMPORT)
        
        if not file_path or not file_path.strip():
            raise ValidationError(field="file_path", reason="文件路径不能为空")
        
        result = self._system.import_students(file_path, mode)
        
        if not result.success and result.total_count > 0:
            raise ServiceImportError(
                file_path=file_path,
                reason=f"导入失败: {result.error_count} 条错误"
            )
        
        return result
    
    def export_students(self,
                        file_path: str,
                        students: Optional[List[StudentDTO]] = None) -> ExportResult:
        """
        导出学生数据
        
        Args:
            file_path: 文件路径
            students: 要导出的学生列表（None 表示全部）
            
        Returns:
            ExportResult: 导出结果
            
        Raises:
            PermissionDeniedError: 权限不足
            ValidationError: 文件路径为空
            ServiceExportError: 导出失败
        """
        self._require_action(ActionType.EXPORT)
        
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
    
    def get_audit_logs(self,
                       operation_type: Optional[OperationType] = None,
                       operator: Optional[str] = None,
                       limit: int = 50) -> List[AuditLogDTO]:
        """
        获取审计日志
        
        Args:
            operation_type: 操作类型筛选
            operator: 操作人筛选
            limit: 最大条数
            
        Returns:
            List[AuditLogDTO]: 日志列表
            
        Raises:
            PermissionDeniedError: 权限不足
        """
        self._require_action(ActionType.VIEW_AUDIT_LOG)
        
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
        """
        检查是否有权限编辑字段
        
        Args:
            field: 字段名
            
        Returns:
            bool: 是否有权限
        """
        return self._permission_policy.can_edit_field(field).allowed
    
    def can_view_field(self, field: str) -> bool:
        """
        检查是否有权限查看字段
        
        Args:
            field: 字段名
            
        Returns:
            bool: 是否有权限
        """
        return self._permission_policy.can_view_field(field).allowed
    
    def get_editable_fields(self) -> List[str]:
        """
        获取所有可编辑字段
        
        Returns:
            List[str]: 可编辑字段列表
        """
        return self._permission_policy.get_editable_fields()
    
    def get_visible_fields(self) -> List[str]:
        """
        获取所有可见字段
        
        Returns:
            List[str]: 可见字段列表
        """
        return self._permission_policy.get_visible_fields()
