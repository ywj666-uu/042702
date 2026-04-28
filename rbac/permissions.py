from enum import Enum, Flag, auto
from typing import Dict, List, Optional, Set, Any
from dataclasses import dataclass, field


class Permission(Flag):
    NONE = 0
    
    VIEW_STUDENT_ID = auto()
    VIEW_STUDENT_NAME = auto()
    VIEW_STUDENT_AGE = auto()
    VIEW_STUDENT_SCORE = auto()
    VIEW_ALL_FIELDS = VIEW_STUDENT_ID | VIEW_STUDENT_NAME | VIEW_STUDENT_AGE | VIEW_STUDENT_SCORE
    
    ADD_STUDENT = auto()
    EDIT_STUDENT_NAME = auto()
    EDIT_STUDENT_AGE = auto()
    EDIT_STUDENT_SCORE = auto()
    EDIT_ALL_FIELDS = EDIT_STUDENT_NAME | EDIT_STUDENT_AGE | EDIT_STUDENT_SCORE
    
    DELETE_STUDENT = auto()
    
    VIEW_RECYCLE_BIN = auto()
    RESTORE_STUDENT = auto()
    PURGE_RECYCLE_BIN = auto()
    
    VIEW_AUDIT_LOG = auto()
    EXPORT_DATA = auto()
    IMPORT_DATA = auto()
    
    MANAGE_ROLES = auto()
    MANAGE_CONFIG = auto()
    
    FULL_ACCESS = (
        VIEW_ALL_FIELDS |
        ADD_STUDENT |
        EDIT_ALL_FIELDS |
        DELETE_STUDENT |
        VIEW_RECYCLE_BIN |
        RESTORE_STUDENT |
        PURGE_RECYCLE_BIN |
        VIEW_AUDIT_LOG |
        EXPORT_DATA |
        IMPORT_DATA |
        MANAGE_ROLES |
        MANAGE_CONFIG
    )


FIELD_PERMISSION_MAP: Dict[str, Permission] = {
    "student_id": Permission.VIEW_STUDENT_ID,
    "name": Permission.VIEW_STUDENT_NAME,
    "age": Permission.VIEW_STUDENT_AGE,
    "score": Permission.VIEW_STUDENT_SCORE
}

EDIT_PERMISSION_MAP: Dict[str, Permission] = {
    "name": Permission.EDIT_STUDENT_NAME,
    "age": Permission.EDIT_STUDENT_AGE,
    "score": Permission.EDIT_STUDENT_SCORE
}


@dataclass
class Role:
    name: str
    display_name: str
    permissions: Permission
    description: str = ""
    is_system: bool = False
    
    def has_permission(self, permission: Permission) -> bool:
        return (self.permissions & permission) == permission
    
    def add_permission(self, permission: Permission):
        self.permissions |= permission
    
    def remove_permission(self, permission: Permission):
        self.permissions &= ~permission


SYSTEM_ROLES: Dict[str, Role] = {
    "admin": Role(
        name="admin",
        display_name="系统管理员",
        permissions=Permission.FULL_ACCESS,
        description="拥有系统所有权限",
        is_system=True
    ),
    "teacher": Role(
        name="teacher",
        display_name="教师",
        permissions=(
            Permission.VIEW_ALL_FIELDS |
            Permission.ADD_STUDENT |
            Permission.EDIT_STUDENT_NAME |
            Permission.EDIT_STUDENT_SCORE |
            Permission.VIEW_RECYCLE_BIN |
            Permission.RESTORE_STUDENT |
            Permission.VIEW_AUDIT_LOG |
            Permission.EXPORT_DATA
        ),
        description="可管理学生信息，但无法删除或清空回收站",
        is_system=True
    ),
    "assistant": Role(
        name="assistant",
        display_name="助教",
        permissions=(
            Permission.VIEW_STUDENT_ID |
            Permission.VIEW_STUDENT_NAME |
            Permission.VIEW_STUDENT_SCORE |
            Permission.EDIT_STUDENT_SCORE |
            Permission.EXPORT_DATA
        ),
        description="仅可查看和修改成绩",
        is_system=True
    ),
    "guest": Role(
        name="guest",
        display_name="访客",
        permissions=(
            Permission.VIEW_STUDENT_ID |
            Permission.VIEW_STUDENT_NAME
        ),
        description="仅可查看学号和姓名，无法查看敏感信息",
        is_system=True
    )
}


@dataclass
class User:
    username: str
    role_name: str
    display_name: Optional[str] = None
    password_hash: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)
    
    def get_display_name(self) -> str:
        return self.display_name or self.username


class PermissionManager:
    def __init__(self):
        self._roles: Dict[str, Role] = dict(SYSTEM_ROLES)
        self._users: Dict[str, User] = {}
        self._current_user: Optional[User] = None
    
    def create_role(self, name: str, display_name: str, 
                     permissions: Permission, description: str = "") -> bool:
        if name in self._roles:
            return False
        
        self._roles[name] = Role(
            name=name,
            display_name=display_name,
            permissions=permissions,
            description=description,
            is_system=False
        )
        return True
    
    def delete_role(self, name: str) -> bool:
        if name not in self._roles:
            return False
        
        role = self._roles[name]
        if role.is_system:
            return False
        
        del self._roles[name]
        return True
    
    def get_role(self, name: str) -> Optional[Role]:
        return self._roles.get(name)
    
    def get_all_roles(self) -> List[Role]:
        return list(self._roles.values())
    
    def create_user(self, username: str, role_name: str, 
                    display_name: Optional[str] = None,
                    password_hash: Optional[str] = None) -> bool:
        if username in self._users:
            return False
        
        if role_name not in self._roles:
            return False
        
        self._users[username] = User(
            username=username,
            role_name=role_name,
            display_name=display_name,
            password_hash=password_hash
        )
        return True
    
    def get_user(self, username: str) -> Optional[User]:
        return self._users.get(username)
    
    def set_current_user(self, user: Optional[User]):
        self._current_user = user
    
    def get_current_user(self) -> Optional[User]:
        return self._current_user
    
    def get_current_role(self) -> Optional[Role]:
        if self._current_user is None:
            return None
        return self._roles.get(self._current_user.role_name)
    
    def has_permission(self, permission: Permission) -> bool:
        role = self.get_current_role()
        if role is None:
            return False
        return role.has_permission(permission)
    
    def can_view_field(self, field_name: str) -> bool:
        permission = FIELD_PERMISSION_MAP.get(field_name)
        if permission is None:
            return False
        return self.has_permission(permission)
    
    def can_edit_field(self, field_name: str) -> bool:
        permission = EDIT_PERMISSION_MAP.get(field_name)
        if permission is None:
            return False
        return self.has_permission(permission)
    
    def filter_student_data(self, student_data: Dict[str, Any]) -> Dict[str, Any]:
        if self.has_permission(Permission.VIEW_ALL_FIELDS):
            return dict(student_data)
        
        result = {}
        for field, value in student_data.items():
            if self.can_view_field(field):
                result[field] = value
            else:
                result[field] = "***"
        
        return result
    
    def get_visible_fields(self) -> List[str]:
        visible = []
        for field, perm in FIELD_PERMISSION_MAP.items():
            if self.has_permission(perm):
                visible.append(field)
        return visible
    
    def get_editable_fields(self) -> List[str]:
        editable = []
        for field, perm in EDIT_PERMISSION_MAP.items():
            if self.has_permission(perm):
                editable.append(field)
        return editable
