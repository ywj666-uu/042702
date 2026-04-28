from typing import Optional, Dict, Any, TypeVar, Generic
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum

from rbac import (
    PermissionManager,
    Permission,
    User,
    Role,
    SYSTEM_ROLES,
    FIELD_PERMISSION_MAP,
    EDIT_PERMISSION_MAP
)
from core import (
    PermissionDeniedError,
    DataNotFoundError
)


T = TypeVar('T')


class ActionType(Enum):
    """操作类型枚举"""
    ADD = "add"
    DELETE = "delete"
    UPDATE = "update"
    VIEW = "view"
    IMPORT = "import"
    EXPORT = "export"
    RESTORE = "restore"
    PURGE = "purge"
    VIEW_AUDIT_LOG = "view_audit_log"
    VIEW_RECYCLE_BIN = "view_recycle_bin"


@dataclass
class PermissionContext:
    """权限检查上下文"""
    action: ActionType
    target_id: Optional[str] = None
    target_type: Optional[str] = None
    fields: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PermissionResult:
    """权限检查结果"""
    allowed: bool
    denied_permission: Optional[Permission] = None
    denied_message: Optional[str] = None
    
    @property
    def denied(self) -> bool:
        return not self.allowed
    
    def raise_if_denied(self):
        """如果权限被拒绝，抛出异常"""
        if self.denied:
            raise PermissionDeniedError(
                permission=str(self.denied_permission) if self.denied_permission else None,
                message=self.denied_message
            )


class AbstractPermissionPolicy(ABC):
    """
    权限策略抽象基类
    
    定义统一的权限检查接口
    """
    
    @abstractmethod
    def check(self, context: PermissionContext) -> PermissionResult:
        """
        检查权限
        
        Args:
            context: 权限检查上下文
            
        Returns:
            PermissionResult 权限检查结果
        """
        pass
    
    @abstractmethod
    def check_permission(self, permission: Permission) -> PermissionResult:
        """
        检查单个权限
        
        Args:
            permission: 要检查的权限
            
        Returns:
            PermissionResult 权限检查结果
        """
        pass
    
    @abstractmethod
    def can_view_field(self, field_name: str) -> PermissionResult:
        """
        检查是否有权限查看字段
        
        Args:
            field_name: 字段名
            
        Returns:
            PermissionResult 权限检查结果
        """
        pass
    
    @abstractmethod
    def can_edit_field(self, field_name: str) -> PermissionResult:
        """
        检查是否有权限编辑字段
        
        Args:
            field_name: 字段名
            
        Returns:
            PermissionResult 权限检查结果
        """
        pass


class RBACPermissionPolicy(AbstractPermissionPolicy):
    """
    基于角色的权限策略实现
    
    使用 RBAC 模块进行权限检查
    """
    
    def __init__(self, permission_manager: PermissionManager):
        self._permission_manager = permission_manager
    
    def _get_current_user_info(self) -> tuple[Optional[User], Optional[Role]]:
        user = self._permission_manager.get_current_user()
        role = self._permission_manager.get_current_role()
        return user, role
    
    def check_permission(self, permission: Permission) -> PermissionResult:
        if self._permission_manager.has_permission(permission):
            return PermissionResult(allowed=True)
        
        return PermissionResult(
            allowed=False,
            denied_permission=permission,
            denied_message=f"缺少权限: {permission.name}"
        )
    
    def check(self, context: PermissionContext) -> PermissionResult:
        action_permission_map = {
            ActionType.ADD: Permission.ADD_STUDENT,
            ActionType.DELETE: Permission.DELETE_STUDENT,
            ActionType.VIEW: Permission.VIEW_STUDENT_ID,
            ActionType.IMPORT: Permission.IMPORT_DATA,
            ActionType.EXPORT: Permission.EXPORT_DATA,
            ActionType.RESTORE: Permission.RESTORE_STUDENT,
            ActionType.PURGE: Permission.PURGE_RECYCLE_BIN,
            ActionType.VIEW_AUDIT_LOG: Permission.VIEW_AUDIT_LOG,
            ActionType.VIEW_RECYCLE_BIN: Permission.VIEW_RECYCLE_BIN,
        }
        
        permission = action_permission_map.get(context.action)
        
        if permission is None:
            return PermissionResult(allowed=True)
        
        return self.check_permission(permission)
    
    def can_view_field(self, field_name: str) -> PermissionResult:
        permission = FIELD_PERMISSION_MAP.get(field_name)
        if permission is None:
            return PermissionResult(allowed=True)
        
        return self.check_permission(permission)
    
    def can_edit_field(self, field_name: str) -> PermissionResult:
        permission = EDIT_PERMISSION_MAP.get(field_name)
        if permission is None:
            return PermissionResult(allowed=True)
        
        return self.check_permission(permission)
    
    def get_visible_fields(self) -> list:
        visible = []
        for field, perm in FIELD_PERMISSION_MAP.items():
            if self._permission_manager.has_permission(perm):
                visible.append(field)
        return visible
    
    def get_editable_fields(self) -> list:
        editable = []
        for field, perm in EDIT_PERMISSION_MAP.items():
            if self._permission_manager.has_permission(perm):
                editable.append(field)
        return editable


class PermissionPolicyFactory:
    """
    权限策略工厂
    
    用于创建不同类型的权限策略
    """
    
    _instance: Optional['PermissionPolicyFactory'] = None
    
    @classmethod
    def get_instance(cls) -> 'PermissionPolicyFactory':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    def create_rbac_policy(self, permission_manager: PermissionManager) -> RBACPermissionPolicy:
        return RBACPermissionPolicy(permission_manager)
    
    def create_policy(self, 
                      policy_type: str,
                      permission_manager: PermissionManager) -> AbstractPermissionPolicy:
        policy_map = {
            "rbac": self.create_rbac_policy,
        }
        
        creator = policy_map.get(policy_type.lower())
        if creator:
            return creator(permission_manager)
        
        return self.create_rbac_policy(permission_manager)


def require_permission(permission: Permission):
    """
    权限检查装饰器
    
    用于装饰需要特定权限的方法
    """
    def decorator(func):
        def wrapper(self, *args, **kwargs):
            policy = getattr(self, '_permission_policy', None)
            if policy is None:
                return func(self, *args, **kwargs)
            
            result = policy.check_permission(permission)
            result.raise_if_denied()
            
            return func(self, *args, **kwargs)
        
        return wrapper
    return decorator


def require_action(action: ActionType):
    """
    操作权限检查装饰器
    
    用于装饰需要特定操作权限的方法
    """
    def decorator(func):
        def wrapper(self, *args, **kwargs):
            policy = getattr(self, '_permission_policy', None)
            if policy is None:
                return func(self, *args, **kwargs)
            
            context = PermissionContext(action=action)
            result = policy.check(context)
            result.raise_if_denied()
            
            return func(self, *args, **kwargs)
        
        return wrapper
    return decorator
