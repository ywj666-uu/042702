from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Tuple, Type, Generic, TypeVar
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import re


class ValidationSeverity(Enum):
    """校验严重程度"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class OperationType(Enum):
    """操作类型"""
    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    UPDATE = "update"
    CREATE = "create"
    CRITICAL = "critical"


@dataclass
class ValidationError:
    """校验错误信息"""
    field: str
    message: str
    severity: ValidationSeverity = ValidationSeverity.ERROR
    value: Optional[Any] = None
    suggestion: Optional[str] = None
    code: str = "unknown"
    
    def __str__(self) -> str:
        return f"[{self.code}] {self.field}: {self.message}"


@dataclass
class ValidationResult:
    """校验结果"""
    is_valid: bool
    errors: List[ValidationError] = field(default_factory=list)
    warnings: List[ValidationError] = field(default_factory=list)
    infos: List[ValidationError] = field(default_factory=list)
    sanitized_data: Dict[str, Any] = field(default_factory=dict)
    original_data: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def has_errors(self) -> bool:
        return len(self.errors) > 0
    
    @property
    def has_warnings(self) -> bool:
        return len(self.warnings) > 0
    
    @property
    def error_count(self) -> int:
        return len(self.errors)
    
    @property
    def warning_count(self) -> int:
        return len(self.warnings)
    
    def add_error(self, error: ValidationError):
        """添加错误"""
        if error.severity == ValidationSeverity.ERROR:
            self.errors.append(error)
        elif error.severity == ValidationSeverity.WARNING:
            self.warnings.append(error)
        elif error.severity == ValidationSeverity.INFO:
            self.infos.append(error)
    
    def get_error_messages(self) -> List[str]:
        """获取所有错误消息"""
        return [str(e) for e in self.errors]
    
    def get_warning_messages(self) -> List[str]:
        """获取所有警告消息"""
        return [str(e) for e in self.warnings]
    
    def combine(self, other: 'ValidationResult') -> 'ValidationResult':
        """合并两个校验结果"""
        result = ValidationResult(
            is_valid=self.is_valid and other.is_valid,
            errors=self.errors + other.errors,
            warnings=self.warnings + other.warnings,
            infos=self.infos + other.infos,
        )
        return result
    
    def raise_if_invalid(self):
        """如果校验失败，抛出异常"""
        if not self.is_valid or self.has_errors:
            raise ValidationException(
                message="参数校验失败",
                validation_result=self
            )


class ValidationException(Exception):
    """校验异常"""
    
    def __init__(self, message: str, validation_result: ValidationResult):
        super().__init__(message)
        self.message = message
        self.validation_result = validation_result
        self.errors = validation_result.errors
    
    def __str__(self) -> str:
        error_msgs = "\n  - ".join([str(e) for e in self.errors])
        return f"{self.message}:\n  - {error_msgs}"


T = TypeVar('T')


class FieldValidator(ABC, Generic[T]):
    """字段校验器基类"""
    
    def __init__(self, 
                 field_name: str,
                 required: bool = False,
                 default_value: Optional[T] = None,
                 description: str = ""):
        self.field_name = field_name
        self.required = required
        self.default_value = default_value
        self.description = description
    
    @abstractmethod
    def validate(self, value: Any) -> Tuple[bool, Optional[ValidationError], Optional[T]]:
        """
        校验字段值
        
        Args:
            value: 待校验的值
            
        Returns:
            Tuple[bool, Optional[ValidationError], Optional[T]]: 
                (是否有效, 错误信息, 清理后的值)
        """
        pass
    
    def __call__(self, value: Any) -> Tuple[bool, Optional[ValidationError], Optional[T]]:
        return self.validate(value)


class StudentIdValidator(FieldValidator[str]):
    """学号校验器"""
    
    PATTERN = re.compile(r'^[Ss]?\d{3,6}$')
    
    def __init__(self, field_name: str = "student_id", **kwargs):
        super().__init__(field_name=field_name, **kwargs)
    
    def validate(self, value: Any) -> Tuple[bool, Optional[ValidationError], Optional[str]]:
        if value is None:
            if self.required:
                error = ValidationError(
                    field=self.field_name,
                    message="学号不能为空",
                    severity=ValidationSeverity.ERROR,
                    code="E001"
                )
                return False, error, None
            return True, None, self.default_value
        
        value_str = str(value).strip()
        
        if not value_str:
            if self.required:
                error = ValidationError(
                    field=self.field_name,
                    message="学号不能为空字符串",
                    severity=ValidationSeverity.ERROR,
                    code="E001"
                )
                return False, error, None
            return True, None, self.default_value
        
        if not self.PATTERN.match(value_str):
            error = ValidationError(
                field=self.field_name,
                message=f"学号格式无效: '{value_str}'，应为 S+3-6位数字 或 纯数字",
                severity=ValidationSeverity.ERROR,
                code="E002",
                value=value_str,
                suggestion="例如: S001, S1234, 001"
            )
            return False, error, None
        
        sanitized = value_str.upper()
        if sanitized[0] != 'S':
            sanitized = 'S' + sanitized
        
        return True, None, sanitized


class NameValidator(FieldValidator[str]):
    """姓名校验器"""
    
    MIN_LENGTH = 2
    MAX_LENGTH = 20
    
    def __init__(self, field_name: str = "name", **kwargs):
        super().__init__(field_name=field_name, **kwargs)
    
    def validate(self, value: Any) -> Tuple[bool, Optional[ValidationError], Optional[str]]:
        if value is None:
            if self.required:
                error = ValidationError(
                    field=self.field_name,
                    message="姓名不能为空",
                    severity=ValidationSeverity.ERROR,
                    code="E010"
                )
                return False, error, None
            return True, None, self.default_value
        
        value_str = str(value).strip()
        
        if not value_str:
            if self.required:
                error = ValidationError(
                    field=self.field_name,
                    message="姓名不能为空字符串",
                    severity=ValidationSeverity.ERROR,
                    code="E010"
                )
                return False, error, None
            return True, None, self.default_value
        
        if len(value_str) < self.MIN_LENGTH:
            error = ValidationError(
                field=self.field_name,
                message=f"姓名长度不能少于 {self.MIN_LENGTH} 个字符",
                severity=ValidationSeverity.ERROR,
                code="E011",
                value=value_str
            )
            return False, error, None
        
        if len(value_str) > self.MAX_LENGTH:
            error = ValidationError(
                field=self.field_name,
                message=f"姓名长度不能超过 {self.MAX_LENGTH} 个字符",
                severity=ValidationSeverity.ERROR,
                code="E012",
                value=value_str
            )
            return False, error, None
        
        return True, None, value_str


class AgeValidator(FieldValidator[int]):
    """年龄校验器"""
    
    MIN_AGE = 6
    MAX_AGE = 100
    
    def __init__(self, field_name: str = "age", **kwargs):
        super().__init__(field_name=field_name, **kwargs)
    
    def validate(self, value: Any) -> Tuple[bool, Optional[ValidationError], Optional[int]]:
        if value is None:
            if self.required:
                error = ValidationError(
                    field=self.field_name,
                    message="年龄不能为空",
                    severity=ValidationSeverity.ERROR,
                    code="E020"
                )
                return False, error, None
            return True, None, self.default_value
        
        try:
            if isinstance(value, str):
                value = value.strip()
                if not value:
                    if self.required:
                        error = ValidationError(
                            field=self.field_name,
                            message="年龄不能为空字符串",
                            severity=ValidationSeverity.ERROR,
                            code="E020"
                        )
                        return False, error, None
                    return True, None, self.default_value
                
                age = int(value)
            else:
                age = int(value)
        except (ValueError, TypeError):
            error = ValidationError(
                field=self.field_name,
                message=f"年龄格式无效: '{value}'，应为整数",
                severity=ValidationSeverity.ERROR,
                code="E021",
                value=value,
                suggestion="例如: 17, 18, 19"
            )
            return False, error, None
        
        if age < self.MIN_AGE:
            error = ValidationError(
                field=self.field_name,
                message=f"年龄不能小于 {self.MIN_AGE} 岁",
                severity=ValidationSeverity.ERROR,
                code="E022",
                value=age
            )
            return False, error, None
        
        if age > self.MAX_AGE:
            error = ValidationError(
                field=self.field_name,
                message=f"年龄不能超过 {self.MAX_AGE} 岁",
                severity=ValidationSeverity.ERROR,
                code="E023",
                value=age
            )
            return False, error, None
        
        return True, None, age


class ScoreValidator(FieldValidator[float]):
    """成绩校验器"""
    
    MIN_SCORE = 0.0
    MAX_SCORE = 100.0
    
    def __init__(self, field_name: str = "score", **kwargs):
        super().__init__(field_name=field_name, **kwargs)
    
    def validate(self, value: Any) -> Tuple[bool, Optional[ValidationError], Optional[float]]:
        if value is None:
            if self.required:
                error = ValidationError(
                    field=self.field_name,
                    message="成绩不能为空",
                    severity=ValidationSeverity.ERROR,
                    code="E030"
                )
                return False, error, None
            return True, None, self.default_value
        
        try:
            if isinstance(value, str):
                value = value.strip()
                if not value:
                    if self.required:
                        error = ValidationError(
                            field=self.field_name,
                            message="成绩不能为空字符串",
                            severity=ValidationSeverity.ERROR,
                            code="E030"
                        )
                        return False, error, None
                    return True, None, self.default_value
                
                score = float(value)
            else:
                score = float(value)
        except (ValueError, TypeError):
            error = ValidationError(
                field=self.field_name,
                message=f"成绩格式无效: '{value}'，应为数字",
                severity=ValidationSeverity.ERROR,
                code="E031",
                value=value,
                suggestion="例如: 85, 92.5, 100"
            )
            return False, error, None
        
        if score < self.MIN_SCORE:
            error = ValidationError(
                field=self.field_name,
                message=f"成绩不能小于 {self.MIN_SCORE} 分",
                severity=ValidationSeverity.ERROR,
                code="E032",
                value=score
            )
            return False, error, None
        
        if score > self.MAX_SCORE:
            error = ValidationError(
                field=self.field_name,
                message=f"成绩不能超过 {self.MAX_SCORE} 分",
                severity=ValidationSeverity.ERROR,
                code="E033",
                value=score
            )
            return False, error, None
        
        return True, None, round(score, 1)


class OperationValidator(ABC):
    """操作校验器基类"""
    
    operation_type: OperationType
    requires_confirmation: bool = False
    is_dry_run_supported: bool = False
    
    def __init__(self):
        self._validators: Dict[str, FieldValidator] = {}
        self._required_fields: List[str] = []
        self._optional_fields: List[str] = []
    
    @property
    def field_validators(self) -> Dict[str, FieldValidator]:
        return self._validators.copy()
    
    @property
    def all_fields(self) -> List[str]:
        return self._required_fields + self._optional_fields
    
    def add_field_validator(self, 
                            field_name: str,
                            validator: FieldValidator,
                            required: bool = True):
        """添加字段校验器"""
        self._validators[field_name] = validator
        
        if required:
            if field_name not in self._required_fields:
                self._required_fields.append(field_name)
            if field_name in self._optional_fields:
                self._optional_fields.remove(field_name)
        else:
            if field_name not in self._optional_fields:
                self._optional_fields.append(field_name)
            if field_name in self._required_fields:
                self._required_fields.remove(field_name)
    
    def validate(self, data: Dict[str, Any]) -> ValidationResult:
        """
        校验操作参数
        
        Args:
            data: 待校验的参数字典
            
        Returns:
            ValidationResult: 校验结果
        """
        result = ValidationResult(
            is_valid=True,
            original_data=data.copy()
        )
        sanitized = {}
        
        for field_name in self._required_fields:
            if field_name not in data:
                error = ValidationError(
                    field=field_name,
                    message=f"缺少必需字段: '{field_name}'",
                    severity=ValidationSeverity.ERROR,
                    code="E901"
                )
                result.is_valid = False
                result.add_error(error)
        
        for field_name, validator in self._validators.items():
            value = data.get(field_name)
            
            is_valid, error, sanitized_value = validator(value)
            
            if not is_valid and error:
                result.is_valid = False
                result.add_error(error)
            elif sanitized_value is not None:
                sanitized[field_name] = sanitized_value
        
        result.sanitized_data = sanitized
        
        return result


class QueryStudentValidator(OperationValidator):
    """查询学生操作校验器"""
    
    operation_type = OperationType.READ
    requires_confirmation = False
    is_dry_run_supported = False
    
    def __init__(self):
        super().__init__()
        self.add_field_validator(
            "student_id",
            StudentIdValidator(required=False),
            required=False
        )
        self.add_field_validator(
            "student_name",
            NameValidator(required=False),
            required=False
        )


class AddStudentValidator(OperationValidator):
    """添加学生操作校验器"""
    
    operation_type = OperationType.CREATE
    requires_confirmation = True
    is_dry_run_supported = True
    
    def __init__(self):
        super().__init__()
        self.add_field_validator(
            "student_id",
            StudentIdValidator(required=True),
            required=True
        )
        self.add_field_validator(
            "name",
            NameValidator(required=True),
            required=True
        )
        self.add_field_validator(
            "age",
            AgeValidator(required=False),
            required=False
        )
        self.add_field_validator(
            "score",
            ScoreValidator(required=False),
            required=False
        )


class UpdateStudentValidator(OperationValidator):
    """更新学生操作校验器"""
    
    operation_type = OperationType.UPDATE
    requires_confirmation = True
    is_dry_run_supported = True
    
    def __init__(self):
        super().__init__()
        self.add_field_validator(
            "student_id",
            StudentIdValidator(required=True),
            required=True
        )
        self.add_field_validator(
            "name",
            NameValidator(required=False),
            required=False
        )
        self.add_field_validator(
            "age",
            AgeValidator(required=False),
            required=False
        )
        self.add_field_validator(
            "score",
            ScoreValidator(required=False),
            required=False
        )


class DeleteStudentValidator(OperationValidator):
    """删除学生操作校验器"""
    
    operation_type = OperationType.DELETE
    requires_confirmation = True
    is_dry_run_supported = True
    
    def __init__(self):
        super().__init__()
        self.add_field_validator(
            "student_id",
            StudentIdValidator(required=True),
            required=True
        )


class StatisticsValidator(OperationValidator):
    """统计查询操作校验器"""
    
    operation_type = OperationType.READ
    requires_confirmation = False
    is_dry_run_supported = False
    
    def __init__(self):
        super().__init__()


class FailingQueryValidator(OperationValidator):
    """不及格学生查询校验器"""
    
    operation_type = OperationType.READ
    requires_confirmation = False
    is_dry_run_supported = False
    
    def __init__(self):
        super().__init__()
        self.add_field_validator(
            "threshold",
            ScoreValidator(required=False, default_value=60.0),
            required=False
        )


class RankQueryValidator(OperationValidator):
    """排名查询校验器"""
    
    operation_type = OperationType.READ
    requires_confirmation = False
    is_dry_run_supported = False
    
    def __init__(self):
        super().__init__()


class DiagnosisValidator(OperationValidator):
    """诊断查询校验器"""
    
    operation_type = OperationType.READ
    requires_confirmation = False
    is_dry_run_supported = False
    
    def __init__(self):
        super().__init__()
        self.add_field_validator(
            "student_id",
            StudentIdValidator(required=False),
            required=False
        )


class AttendanceValidator(OperationValidator):
    """考勤查询校验器"""
    
    operation_type = OperationType.READ
    requires_confirmation = False
    is_dry_run_supported = False
    
    def __init__(self):
        super().__init__()
        self.add_field_validator(
            "student_id",
            StudentIdValidator(required=False),
            required=False
        )


@dataclass
class OperationSchema:
    """操作 Schema 定义"""
    intent_type: Any
    operation_type: OperationType
    validator_class: Type[OperationValidator]
    requires_confirmation: bool
    is_dry_run_supported: bool
    description: str
    category: str = "read"


class SchemaRegistry:
    """Schema 注册表"""
    
    def __init__(self):
        self._schemas: Dict[Any, OperationSchema] = {}
        self._validators: Dict[Any, OperationValidator] = {}
    
    def register(self, schema: OperationSchema):
        """注册 Schema"""
        self._schemas[schema.intent_type] = schema
        self._validators[schema.intent_type] = schema.validator_class()
    
    def get_schema(self, intent_type: Any) -> Optional[OperationSchema]:
        """获取 Schema"""
        return self._schemas.get(intent_type)
    
    def get_validator(self, intent_type: Any) -> Optional[OperationValidator]:
        """获取校验器"""
        return self._validators.get(intent_type)
    
    def get_all_schemas(self) -> Dict[Any, OperationSchema]:
        """获取所有 Schema"""
        return self._schemas.copy()
    
    def is_write_operation(self, intent_type: Any) -> bool:
        """检查是否为写操作"""
        schema = self.get_schema(intent_type)
        if schema is None:
            return False
        
        write_types = [
            OperationType.CREATE,
            OperationType.UPDATE,
            OperationType.DELETE,
            OperationType.CRITICAL
        ]
        return schema.operation_type in write_types
    
    def requires_confirmation(self, intent_type: Any) -> bool:
        """检查是否需要确认"""
        schema = self.get_schema(intent_type)
        if schema is None:
            return False
        return schema.requires_confirmation


def create_schema_registry() -> SchemaRegistry:
    """创建默认的 Schema 注册表"""
    from ai.nlu import IntentType
    
    registry = SchemaRegistry()
    
    schemas = [
        OperationSchema(
            intent_type=IntentType.QUERY_STUDENT,
            operation_type=OperationType.READ,
            validator_class=QueryStudentValidator,
            requires_confirmation=False,
            is_dry_run_supported=False,
            description="查询学生信息",
            category="read"
        ),
        OperationSchema(
            intent_type=IntentType.QUERY_STATISTICS,
            operation_type=OperationType.READ,
            validator_class=StatisticsValidator,
            requires_confirmation=False,
            is_dry_run_supported=False,
            description="查询统计信息",
            category="read"
        ),
        OperationSchema(
            intent_type=IntentType.QUERY_FAILING,
            operation_type=OperationType.READ,
            validator_class=FailingQueryValidator,
            requires_confirmation=False,
            is_dry_run_supported=False,
            description="查询不及格学生",
            category="read"
        ),
        OperationSchema(
            intent_type=IntentType.QUERY_SCORE_RANK,
            operation_type=OperationType.READ,
            validator_class=RankQueryValidator,
            requires_confirmation=False,
            is_dry_run_supported=False,
            description="查询成绩排名",
            category="read"
        ),
        OperationSchema(
            intent_type=IntentType.ADD_STUDENT,
            operation_type=OperationType.CREATE,
            validator_class=AddStudentValidator,
            requires_confirmation=True,
            is_dry_run_supported=True,
            description="添加学生",
            category="write"
        ),
        OperationSchema(
            intent_type=IntentType.UPDATE_STUDENT,
            operation_type=OperationType.UPDATE,
            validator_class=UpdateStudentValidator,
            requires_confirmation=True,
            is_dry_run_supported=True,
            description="更新学生信息",
            category="write"
        ),
        OperationSchema(
            intent_type=IntentType.DELETE_STUDENT,
            operation_type=OperationType.DELETE,
            validator_class=DeleteStudentValidator,
            requires_confirmation=True,
            is_dry_run_supported=True,
            description="删除学生",
            category="write"
        ),
        OperationSchema(
            intent_type=IntentType.GET_DIAGNOSIS,
            operation_type=OperationType.READ,
            validator_class=DiagnosisValidator,
            requires_confirmation=False,
            is_dry_run_supported=False,
            description="获取学习诊断",
            category="read"
        ),
        OperationSchema(
            intent_type=IntentType.GET_ADVICE,
            operation_type=OperationType.READ,
            validator_class=DiagnosisValidator,
            requires_confirmation=False,
            is_dry_run_supported=False,
            description="获取学习建议",
            category="read"
        ),
        OperationSchema(
            intent_type=IntentType.QUERY_ATTENDANCE,
            operation_type=OperationType.READ,
            validator_class=AttendanceValidator,
            requires_confirmation=False,
            is_dry_run_supported=False,
            description="查询考勤",
            category="read"
        ),
    ]
    
    for schema in schemas:
        registry.register(schema)
    
    return registry
