import json
import os
from datetime import datetime
from enum import Enum
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field, asdict
from contextlib import contextmanager


class OperationType(Enum):
    ADD = "ADD"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    RESTORE = "RESTORE"
    PURGE = "PURGE"
    IMPORT = "IMPORT"
    EXPORT = "EXPORT"
    LOGIN = "LOGIN"
    LOGOUT = "LOGOUT"
    CONFIG_CHANGE = "CONFIG_CHANGE"
    STORAGE_SWITCH = "STORAGE_SWITCH"


OPERATION_DISPLAY: Dict[OperationType, str] = {
    OperationType.ADD: "添加学生",
    OperationType.UPDATE: "修改学生",
    OperationType.DELETE: "删除学生",
    OperationType.RESTORE: "恢复学生",
    OperationType.PURGE: "清空回收站",
    OperationType.IMPORT: "导入数据",
    OperationType.EXPORT: "导出数据",
    OperationType.LOGIN: "用户登录",
    OperationType.LOGOUT: "用户登出",
    OperationType.CONFIG_CHANGE: "配置修改",
    OperationType.STORAGE_SWITCH: "存储切换"
}


@dataclass
class AuditLogEntry:
    timestamp: str
    operation_type: str
    operator: str
    operator_role: str
    target_id: Optional[str]
    details: Dict[str, Any]
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    log_id: str = ""
    
    def __post_init__(self):
        if not self.log_id:
            timestamp_obj = datetime.fromisoformat(self.timestamp.replace('Z', '+00:00'))
            self.log_id = f"LOG_{timestamp_obj.strftime('%Y%m%d%H%M%S')}_{id(self)}"
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AuditLogEntry':
        return cls(**data)
    
    def get_display_operation(self) -> str:
        try:
            op_type = OperationType(self.operation_type)
            return OPERATION_DISPLAY.get(op_type, self.operation_type)
        except ValueError:
            return self.operation_type


class AuditLogger:
    def __init__(self, log_file: str = "audit_log.json", max_logs: int = 10000):
        self.log_file = log_file
        self.max_logs = max_logs
        self._logs: List[AuditLogEntry] = []
        self._load_logs()
    
    def _load_logs(self):
        if not os.path.exists(self.log_file):
            self._logs = []
            return
        
        try:
            with open(self.log_file, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if not content:
                    self._logs = []
                    return
                
                data = json.loads(content)
                if isinstance(data, list):
                    self._logs = [AuditLogEntry.from_dict(item) for item in data]
                else:
                    self._logs = []
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            print(f"警告：加载审计日志失败: {e}，创建新日志")
            self._logs = []
        except Exception as e:
            print(f"警告：加载审计日志时发生未知错误: {e}")
            self._logs = []
    
    def _save_logs(self) -> bool:
        try:
            if len(self._logs) > self.max_logs:
                self._logs = self._logs[-self.max_logs:]
            
            data = [log.to_dict() for log in self._logs]
            with open(self.log_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"警告：保存审计日志失败: {e}")
            return False
    
    def log(self, 
            operation_type: OperationType,
            operator: str,
            operator_role: str = "unknown",
            target_id: Optional[str] = None,
            details: Optional[Dict[str, Any]] = None,
            ip_address: Optional[str] = None,
            user_agent: Optional[str] = None) -> bool:
        
        timestamp = datetime.now().isoformat()
        
        entry = AuditLogEntry(
            timestamp=timestamp,
            operation_type=operation_type.value,
            operator=operator,
            operator_role=operator_role,
            target_id=target_id,
            details=details or {},
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        self._logs.append(entry)
        return self._save_logs()
    
    def log_add(self, operator: str, operator_role: str, 
                student_id: str, student_data: Dict[str, Any]) -> bool:
        return self.log(
            operation_type=OperationType.ADD,
            operator=operator,
            operator_role=operator_role,
            target_id=student_id,
            details={"action": "add", "new_data": student_data}
        )
    
    def log_update(self, operator: str, operator_role: str,
                   student_id: str, old_data: Dict[str, Any], 
                   new_data: Dict[str, Any]) -> bool:
        changes = {}
        for key in set(old_data.keys()) | set(new_data.keys()):
            old_val = old_data.get(key)
            new_val = new_data.get(key)
            if old_val != new_val:
                changes[key] = {"old": old_val, "new": new_val}
        
        return self.log(
            operation_type=OperationType.UPDATE,
            operator=operator,
            operator_role=operator_role,
            target_id=student_id,
            details={"action": "update", "changes": changes}
        )
    
    def log_delete(self, operator: str, operator_role: str,
                   student_id: str, student_data: Dict[str, Any]) -> bool:
        return self.log(
            operation_type=OperationType.DELETE,
            operator=operator,
            operator_role=operator_role,
            target_id=student_id,
            details={"action": "delete", "deleted_data": student_data}
        )
    
    def log_restore(self, operator: str, operator_role: str,
                    student_id: str) -> bool:
        return self.log(
            operation_type=OperationType.RESTORE,
            operator=operator,
            operator_role=operator_role,
            target_id=student_id,
            details={"action": "restore"}
        )
    
    def log_purge(self, operator: str, operator_role: str,
                  count: int) -> bool:
        return self.log(
            operation_type=OperationType.PURGE,
            operator=operator,
            operator_role=operator_role,
            target_id=None,
            details={"action": "purge", "purged_count": count}
        )
    
    def log_import(self, operator: str, operator_role: str,
                   count: int, source: str) -> bool:
        return self.log(
            operation_type=OperationType.IMPORT,
            operator=operator,
            operator_role=operator_role,
            target_id=None,
            details={"action": "import", "count": count, "source": source}
        )
    
    def log_export(self, operator: str, operator_role: str,
                   count: int, destination: str) -> bool:
        return self.log(
            operation_type=OperationType.EXPORT,
            operator=operator,
            operator_role=operator_role,
            target_id=None,
            details={"action": "export", "count": count, "destination": destination}
        )
    
    def log_login(self, operator: str, operator_role: str, success: bool) -> bool:
        return self.log(
            operation_type=OperationType.LOGIN,
            operator=operator,
            operator_role=operator_role,
            target_id=None,
            details={"action": "login", "success": success}
        )
    
    def log_logout(self, operator: str, operator_role: str) -> bool:
        return self.log(
            operation_type=OperationType.LOGOUT,
            operator=operator,
            operator_role=operator_role,
            target_id=None,
            details={"action": "logout"}
        )
    
    def get_logs(self, 
                 operation_type: Optional[OperationType] = None,
                 operator: Optional[str] = None,
                 start_time: Optional[str] = None,
                 end_time: Optional[str] = None,
                 limit: Optional[int] = None) -> List[AuditLogEntry]:
        
        filtered = self._logs
        
        if operation_type:
            filtered = [log for log in filtered if log.operation_type == operation_type.value]
        
        if operator:
            filtered = [log for log in filtered if log.operator == operator]
        
        if start_time:
            filtered = [log for log in filtered if log.timestamp >= start_time]
        
        if end_time:
            filtered = [log for log in filtered if log.timestamp <= end_time]
        
        if limit:
            filtered = filtered[-limit:]
        
        return list(filtered)
    
    def get_all_logs(self) -> List[AuditLogEntry]:
        return list(self._logs)
    
    def clear_logs(self, operator: str, operator_role: str) -> bool:
        self.log(
            operation_type=OperationType.CONFIG_CHANGE,
            operator=operator,
            operator_role=operator_role,
            target_id=None,
            details={"action": "clear_audit_logs", "log_count": len(self._logs)}
        )
        
        self._logs = []
        return self._save_logs()
    
    def get_log_count(self) -> int:
        return len(self._logs)


@contextmanager
def audit_operation(logger: AuditLogger, 
                    operation_type: OperationType,
                    operator: str,
                    operator_role: str,
                    target_id: Optional[str] = None):
    """
    上下文管理器，用于记录操作开始和结束
    """
    details = {"status": "started"}
    logger.log(operation_type, operator, operator_role, target_id, details)
    
    try:
        yield
        details = {"status": "success"}
        logger.log(operation_type, operator, operator_role, target_id, details)
    except Exception as e:
        details = {"status": "failed", "error": str(e)}
        logger.log(operation_type, operator, operator_role, target_id, details)
        raise
