import sys
import traceback
from typing import Optional, Callable, Any, TypeVar, Dict, List
from dataclasses import dataclass, field
from datetime import datetime
from contextlib import contextmanager
from functools import wraps

from .exceptions import (
    BusinessException,
    PermissionDeniedError,
    DataNotFoundError,
    ValidationError,
    OperationCancelledError,
    get_error_code,
    get_user_message
)


T = TypeVar('T')


@dataclass
class ErrorRecord:
    timestamp: str
    error_code: str
    message: str
    full_details: str
    is_business_error: bool
    context: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "error_code": self.error_code,
            "message": self.message,
            "is_business_error": self.is_business_error,
            "context": self.context
        }


class ErrorHandler:
    def __init__(self):
        self._error_records: List[ErrorRecord] = []
        self._max_records: int = 1000
        self._on_error_callbacks: List[Callable[[ErrorRecord], None]] = []
    
    def register_callback(self, callback: Callable[[ErrorRecord], None]):
        self._on_error_callbacks.append(callback)
    
    def _record_error(self, 
                      exc: Exception,
                      context: Optional[Dict[str, Any]] = None) -> ErrorRecord:
        timestamp = datetime.now().isoformat()
        error_code = get_error_code(exc)
        message = get_user_message(exc)
        is_business = isinstance(exc, BusinessException)
        
        full_details = "".join(traceback.format_exception(
            type(exc), exc, exc.__traceback__
        ))
        
        record = ErrorRecord(
            timestamp=timestamp,
            error_code=error_code,
            message=message,
            full_details=full_details,
            is_business_error=is_business,
            context=context or {}
        )
        
        if len(self._error_records) >= self._max_records:
            self._error_records = self._error_records[-self._max_records//2:]
        
        self._error_records.append(record)
        
        for callback in self._on_error_callbacks:
            try:
                callback(record)
            except Exception:
                pass
        
        return record
    
    def get_error_records(self, 
                          error_code: Optional[str] = None,
                          is_business: Optional[bool] = None,
                          limit: int = 100) -> List[ErrorRecord]:
        records = reversed(self._error_records)
        
        if error_code:
            records = (r for r in records if r.error_code == error_code)
        
        if is_business is not None:
            records = (r for r in records if r.is_business_error == is_business)
        
        return list(records)[:limit]
    
    def get_last_error(self) -> Optional[ErrorRecord]:
        if self._error_records:
            return self._error_records[-1]
        return None
    
    def clear_errors(self):
        self._error_records.clear()


_global_error_handler: Optional[ErrorHandler] = None


def get_global_handler() -> ErrorHandler:
    global _global_error_handler
    if _global_error_handler is None:
        _global_error_handler = ErrorHandler()
    return _global_error_handler


def handle_exception(exc: Exception, 
                     context: Optional[Dict[str, Any]] = None,
                     re_raise: bool = False) -> ErrorRecord:
    handler = get_global_handler()
    record = handler._record_error(exc, context)
    
    if re_raise:
        raise exc.with_traceback(exc.__traceback__)
    
    return record


def error_handler(
    context: Optional[Dict[str, Any]] = None,
    catch_types: tuple = (Exception,),
    exclude_types: tuple = (),
    re_raise: bool = False,
    log_to_console: bool = True,
    show_traceback: bool = False
):
    def decorator(func: Callable[..., T]) -> Callable[..., Optional[T]]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Optional[T]:
            try:
                return func(*args, **kwargs)
            except exclude_types:
                raise
            except catch_types as exc:
                ctx = context or {}
                ctx.update({
                    "function": func.__name__,
                    "module": func.__module__
                })
                
                record = handle_exception(exc, ctx, re_raise=False)
                
                if log_to_console:
                    if isinstance(exc, OperationCancelledError):
                        print(f"\n{record.message}")
                    elif isinstance(exc, BusinessException):
                        print(f"\n[错误] {record.message}")
                    else:
                        print(f"\n[系统错误] {record.message}")
                    
                    if show_traceback and not isinstance(exc, (BusinessException, OperationCancelledError)):
                        print("\n详细信息:")
                        print(record.full_details)
                
                if re_raise:
                    raise
                
                return None
        
        return wrapper
    return decorator


@contextmanager
def error_context(
    context_name: str = "",
    context: Optional[Dict[str, Any]] = None,
    re_raise: bool = False,
    log_to_console: bool = True
):
    ctx = context or {}
    if context_name:
        ctx["context_name"] = context_name
    
    try:
        yield
    except Exception as exc:
        record = handle_exception(exc, ctx, re_raise=False)
        
        if log_to_console:
            if isinstance(exc, OperationCancelledError):
                print(f"\n{record.message}")
            elif isinstance(exc, BusinessException):
                print(f"\n[错误] {record.message}")
            else:
                print(f"\n[系统错误] {record.message}")
        
        if re_raise:
            raise


def service_method(
    required_permission: Optional[str] = None,
    context: Optional[Dict[str, Any]] = None
):
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(self, *args, **kwargs) -> T:
            if required_permission:
                from rbac import Permission
                
                perm_enum = None
                for perm in Permission:
                    if perm.name == required_permission or str(perm.value) == required_permission:
                        perm_enum = perm
                        break
                
                if perm_enum and hasattr(self, '_permission_manager'):
                    if not self._permission_manager.has_permission(perm_enum):
                        from core.exceptions import PermissionDeniedError
                        raise PermissionDeniedError(
                            permission=required_permission,
                            message=f"权限不足，需要 {required_permission} 权限"
                        )
            
            return func(self, *args, **kwargs)
        
        return wrapper
    return decorator


def setup_global_exception_hook():
    original_hook = sys.excepthook
    
    def custom_hook(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            original_hook(exc_type, exc_value, exc_traceback)
            return
        
        exc = exc_value.with_traceback(exc_traceback)
        record = handle_exception(exc, {"source": "global_excepthook"})
        
        print(f"\n[未捕获异常] {record.message}")
        
        if not isinstance(exc, BusinessException):
            print("\n详细信息:")
            print(record.full_details)
    
    sys.excepthook = custom_hook


def get_friendly_message(exc: Exception) -> str:
    if isinstance(exc, PermissionDeniedError):
        return f"权限不足：{exc.message}"
    elif isinstance(exc, DataNotFoundError):
        return f"数据不存在：{exc.message}"
    elif isinstance(exc, ValidationError):
        return f"数据验证失败：{exc.message}"
    elif isinstance(exc, OperationCancelledError):
        return exc.message
    elif isinstance(exc, BusinessException):
        return exc.message
    else:
        return f"系统错误：{str(exc)}"


setup_global_exception_hook()
