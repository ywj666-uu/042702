from typing import Optional, Any


class BusinessException(Exception):
    error_code: str = "BUSINESS_ERROR"
    http_code: int = 400
    user_message: str = "业务操作失败"
    
    def __init__(self, 
                 message: Optional[str] = None,
                 details: Optional[Any] = None,
                 cause: Optional[Exception] = None):
        self.message = message or self.user_message
        self.details = details
        self.cause = cause
        super().__init__(self.message)
    
    def __str__(self):
        return f"[{self.error_code}] {self.message}"
    
    def to_dict(self) -> dict:
        return {
            "error_code": self.error_code,
            "message": self.message,
            "details": self.details
        }


class PermissionDeniedError(BusinessException):
    error_code: str = "PERMISSION_DENIED"
    http_code: int = 403
    user_message: str = "权限不足，无法执行此操作"
    
    def __init__(self, 
                 permission: Optional[str] = None,
                 message: Optional[str] = None,
                 details: Optional[Any] = None):
        self.permission = permission
        if message is None:
            if permission:
                message = f"权限不足，缺少 {permission} 权限"
            else:
                message = self.user_message
        super().__init__(message, details)


class DataNotFoundError(BusinessException):
    error_code: str = "DATA_NOT_FOUND"
    http_code: int = 404
    user_message: str = "请求的数据不存在"
    
    def __init__(self,
                 entity: Optional[str] = None,
                 entity_id: Optional[str] = None,
                 message: Optional[str] = None,
                 details: Optional[Any] = None):
        self.entity = entity
        self.entity_id = entity_id
        if message is None:
            if entity and entity_id:
                message = f"{entity} (ID: {entity_id}) 不存在"
            elif entity:
                message = f"{entity} 不存在"
            else:
                message = self.user_message
        super().__init__(message, details)


class DuplicateKeyError(BusinessException):
    error_code: str = "DUPLICATE_KEY"
    http_code: int = 409
    user_message: str = "数据已存在"
    
    def __init__(self,
                 key_name: Optional[str] = None,
                 key_value: Optional[str] = None,
                 message: Optional[str] = None,
                 details: Optional[Any] = None):
        self.key_name = key_name
        self.key_value = key_value
        if message is None:
            if key_name and key_value:
                message = f"{key_name} '{key_value}' 已存在"
            elif key_name:
                message = f"{key_name} 已存在"
            else:
                message = self.user_message
        super().__init__(message, details)


class ValidationError(BusinessException):
    error_code: str = "VALIDATION_ERROR"
    http_code: int = 400
    user_message: str = "数据验证失败"
    
    def __init__(self,
                 field: Optional[str] = None,
                 reason: Optional[str] = None,
                 message: Optional[str] = None,
                 details: Optional[Any] = None):
        self.field = field
        self.reason = reason
        if message is None:
            if field and reason:
                message = f"{field} 验证失败: {reason}"
            elif field:
                message = f"{field} 验证失败"
            else:
                message = self.user_message
        super().__init__(message, details)


class OperationCancelledError(BusinessException):
    error_code: str = "OPERATION_CANCELLED"
    http_code: int = 200
    user_message: str = "操作已取消"
    
    def __init__(self,
                 message: Optional[str] = None,
                 details: Optional[Any] = None):
        super().__init__(message or self.user_message, details)


class FileIOError(BusinessException):
    error_code: str = "FILE_IO_ERROR"
    http_code: int = 500
    user_message: str = "文件操作失败"
    
    def __init__(self,
                 operation: Optional[str] = None,
                 file_path: Optional[str] = None,
                 message: Optional[str] = None,
                 details: Optional[Any] = None):
        self.operation = operation
        self.file_path = file_path
        if message is None:
            if operation and file_path:
                message = f"{operation} 文件失败: {file_path}"
            elif operation:
                message = f"{operation} 文件失败"
            else:
                message = self.user_message
        super().__init__(message, details)


class AuthenticationError(BusinessException):
    error_code: str = "AUTHENTICATION_ERROR"
    http_code: int = 401
    user_message: str = "认证失败"
    
    def __init__(self,
                 username: Optional[str] = None,
                 reason: Optional[str] = None,
                 message: Optional[str] = None,
                 details: Optional[Any] = None):
        self.username = username
        self.reason = reason
        if message is None:
            if username and reason:
                message = f"用户 '{username}' 认证失败: {reason}"
            elif username:
                message = f"用户 '{username}' 认证失败"
            else:
                message = self.user_message
        super().__init__(message, details)


class MaxAttemptsExceededError(BusinessException):
    error_code: str = "MAX_ATTEMPTS_EXCEEDED"
    http_code: int = 429
    user_message: str = "尝试次数过多"
    
    def __init__(self,
                 operation: Optional[str] = None,
                 max_attempts: Optional[int] = None,
                 message: Optional[str] = None,
                 details: Optional[Any] = None):
        self.operation = operation
        self.max_attempts = max_attempts
        if message is None:
            if operation and max_attempts:
                message = f"{operation} 尝试次数过多（最多 {max_attempts} 次）"
            elif max_attempts:
                message = f"尝试次数过多（最多 {max_attempts} 次）"
            else:
                message = self.user_message
        super().__init__(message, details)


class ImportError(BusinessException):
    error_code: str = "IMPORT_ERROR"
    http_code: int = 400
    user_message: str = "数据导入失败"
    
    def __init__(self,
                 file_path: Optional[str] = None,
                 row: Optional[int] = None,
                 reason: Optional[str] = None,
                 message: Optional[str] = None,
                 details: Optional[Any] = None):
        self.file_path = file_path
        self.row = row
        self.reason = reason
        if message is None:
            if file_path and row and reason:
                message = f"导入文件 '{file_path}' 第 {row} 行失败: {reason}"
            elif file_path and reason:
                message = f"导入文件 '{file_path}' 失败: {reason}"
            elif reason:
                message = f"导入失败: {reason}"
            else:
                message = self.user_message
        super().__init__(message, details)


class ExportError(BusinessException):
    error_code: str = "EXPORT_ERROR"
    http_code: int = 500
    user_message: str = "数据导出失败"
    
    def __init__(self,
                 file_path: Optional[str] = None,
                 reason: Optional[str] = None,
                 message: Optional[str] = None,
                 details: Optional[Any] = None):
        self.file_path = file_path
        self.reason = reason
        if message is None:
            if file_path and reason:
                message = f"导出到 '{file_path}' 失败: {reason}"
            elif file_path:
                message = f"导出到 '{file_path}' 失败"
            else:
                message = self.user_message
        super().__init__(message, details)


class InvalidOperationError(BusinessException):
    error_code: str = "INVALID_OPERATION"
    http_code: int = 400
    user_message: str = "无效的操作"
    
    def __init__(self,
                 operation: Optional[str] = None,
                 reason: Optional[str] = None,
                 message: Optional[str] = None,
                 details: Optional[Any] = None):
        self.operation = operation
        self.reason = reason
        if message is None:
            if operation and reason:
                message = f"操作 '{operation}' 无效: {reason}"
            elif operation:
                message = f"操作 '{operation}' 无效"
            else:
                message = self.user_message
        super().__init__(message, details)


def is_business_exception(exc: Exception) -> bool:
    return isinstance(exc, BusinessException)


def get_error_code(exc: Exception) -> str:
    if isinstance(exc, BusinessException):
        return exc.error_code
    return "UNKNOWN_ERROR"


def get_user_message(exc: Exception) -> str:
    if isinstance(exc, BusinessException):
        return exc.message
    return f"发生未知错误: {str(exc)}"
