# -*- coding: utf-8 -*-
"""
会话上下文与状态隔离模块

使用 contextvars 实现用户会话状态隔离，彻底摒弃单例模式。
每个用户会话拥有独立的 ConfirmationRequest、ActionPlan 等状态。
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Tuple, Callable, TypeVar, Generic
from dataclasses import dataclass, field, asdict
from enum import Enum
from datetime import datetime
import contextvars
import threading
import uuid
import json


T = TypeVar('T')


class SessionStatus(Enum):
    """会话状态"""
    ACTIVE = "active"
    IDLE = "idle"
    PENDING_CONFIRMATION = "pending_confirmation"
    EXPIRED = "expired"
    CLOSED = "closed"


@dataclass
class SessionMetadata:
    """会话元数据"""
    session_id: str
    user_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    last_activity: datetime = field(default_factory=datetime.now)
    request_count: int = 0
    timeout_seconds: int = 300
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_activity": self.last_activity.isoformat() if self.last_activity else None,
            "request_count": self.request_count,
            "timeout_seconds": self.timeout_seconds,
        }


class SessionContext:
    """
    会话上下文
    
    管理单个用户会话的所有状态：
    - 待确认的请求 (pending_request)
    - 确认请求历史
    - 会话元数据
    """
    
    def __init__(self, 
                 session_id: Optional[str] = None,
                 user_id: Optional[str] = None,
                 timeout_seconds: int = 300):
        
        self._session_id = session_id or self._generate_session_id()
        self._metadata = SessionMetadata(
            session_id=self._session_id,
            user_id=user_id,
            timeout_seconds=timeout_seconds
        )
        
        self._pending_request: Optional[Any] = None
        self._request_history: List[Any] = []
        self._context_data: Dict[str, Any] = {}
        self._status: SessionStatus = SessionStatus.IDLE
        
        self._lock = threading.RLock()
    
    @staticmethod
    def _generate_session_id() -> str:
        """生成会话ID"""
        return f"SESSION-{uuid.uuid4().hex[:12].upper()}"
    
    @property
    def session_id(self) -> str:
        return self._session_id
    
    @property
    def metadata(self) -> SessionMetadata:
        return self._metadata
    
    @property
    def status(self) -> SessionStatus:
        return self._status
    
    @property
    def pending_request(self) -> Optional[Any]:
        """获取待确认请求"""
        with self._lock:
            return self._pending_request
    
    @property
    def has_pending_confirmation(self) -> bool:
        """是否有待确认请求"""
        with self._lock:
            if self._pending_request is None:
                return False
            from .secure_nli import ConfirmationStatus
            return self._pending_request.status == ConfirmationStatus.PENDING
    
    @property
    def request_history(self) -> List[Any]:
        """获取请求历史"""
        with self._lock:
            return self._request_history.copy()
    
    def set_pending_request(self, request: Any) -> None:
        """
        设置待确认请求
        
        Args:
            request: ConfirmationRequest 对象
        """
        with self._lock:
            if self._pending_request is not None:
                self._request_history.append(self._pending_request)
            
            self._pending_request = request
            self._status = SessionStatus.PENDING_CONFIRMATION
            self._touch()
    
    def clear_pending_request(self) -> Optional[Any]:
        """
        清除待确认请求
        
        Returns:
            被清除的请求（如果有）
        """
        with self._lock:
            old_request = self._pending_request
            
            if old_request is not None:
                self._request_history.append(old_request)
            
            self._pending_request = None
            self._status = SessionStatus.IDLE
            
            return old_request
    
    def confirm_pending(self) -> Tuple[bool, str, Optional[Any]]:
        """
        确认待确认请求
        
        Returns:
            Tuple[bool, str, Optional[Any]]: (成功, 消息, 确认的请求)
        """
        from .secure_nli import ConfirmationStatus
        
        with self._lock:
            if self._pending_request is None:
                return False, "没有待确认的请求", None
            
            if self._pending_request.status != ConfirmationStatus.PENDING:
                return False, f"请求状态不是待确认: {self._pending_request.status.value}", None
            
            if self._is_request_expired():
                self._pending_request.status = ConfirmationStatus.TIMEOUT
                self.clear_pending_request()
                return False, "确认请求已超时", None
            
            self._pending_request.confirm()
            confirmed_request = self._pending_request
            self.clear_pending_request()
            
            return True, "操作已确认执行", confirmed_request
    
    def reject_pending(self) -> Tuple[bool, str]:
        """
        拒绝待确认请求
        
        Returns:
            Tuple[bool, str]: (成功, 消息)
        """
        from .secure_nli import ConfirmationStatus
        
        with self._lock:
            if self._pending_request is None:
                return False, "没有待确认的请求"
            
            self._pending_request.reject()
            self.clear_pending_request()
            
            return True, "操作已取消"
    
    def _is_request_expired(self) -> bool:
        """检查请求是否过期"""
        if self._pending_request is None:
            return False
        
        plan = getattr(self._pending_request, 'plan', None)
        if plan is None:
            return False
        
        expires_at = getattr(plan, 'expires_at', None)
        if expires_at is None:
            return False
        
        return datetime.now() > expires_at
    
    def _touch(self) -> None:
        """更新最后活动时间"""
        self._metadata.last_activity = datetime.now()
        self._metadata.request_count += 1
    
    def is_expired(self) -> bool:
        """检查会话是否过期"""
        elapsed = (datetime.now() - self._metadata.last_activity).total_seconds()
        return elapsed > self._metadata.timeout_seconds
    
    def set(self, key: str, value: Any) -> None:
        """设置会话数据"""
        with self._lock:
            self._context_data[key] = value
            self._touch()
    
    def get(self, key: str, default: Any = None) -> Any:
        """获取会话数据"""
        with self._lock:
            self._touch()
            return self._context_data.get(key, default)
    
    def close(self) -> None:
        """关闭会话"""
        with self._lock:
            self._status = SessionStatus.CLOSED
            self._pending_request = None
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        with self._lock:
            return {
                "session_id": self._session_id,
                "status": self._status.value,
                "metadata": self._metadata.to_dict(),
                "has_pending_confirmation": self.has_pending_confirmation,
                "pending_request_id": self._pending_request.request_id if self._pending_request else None,
                "context_data_keys": list(self._context_data.keys()),
            }


_current_session: contextvars.ContextVar[Optional[SessionContext]] = contextvars.ContextVar(
    'current_session',
    default=None
)


def get_current_session() -> Optional[SessionContext]:
    """
    获取当前线程的会话上下文
    
    Returns:
        Optional[SessionContext]: 当前会话，如果没有则返回 None
    """
    return _current_session.get()


def set_current_session(session: Optional[SessionContext]) -> None:
    """
    设置当前线程的会话上下文
    
    Args:
        session: 会话上下文或 None
    """
    _current_session.set(session)


def clear_current_session() -> None:
    """清除当前线程的会话上下文"""
    _current_session.set(None)


class SessionScope:
    """
    会话作用域上下文管理器
    
    使用方式:
        with SessionScope(session_id="user-123"):
            # 此代码块内的所有操作都使用该会话
            response = nli.process(user_input)
    """
    
    def __init__(self, 
                 session: Optional[SessionContext] = None,
                 session_id: Optional[str] = None,
                 user_id: Optional[str] = None):
        self._session = session
        self._session_id = session_id
        self._user_id = user_id
        self._old_session: Optional[SessionContext] = None
    
    def __enter__(self) -> SessionContext:
        """进入作用域"""
        self._old_session = get_current_session()
        
        if self._session is None:
            self._session = SessionContext(
                session_id=self._session_id,
                user_id=self._user_id
            )
        
        set_current_session(self._session)
        return self._session
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        """退出作用域"""
        if self._old_session is not None:
            set_current_session(self._old_session)
        else:
            clear_current_session()
        
        return False


class SessionManager:
    """
    会话管理器
    
    管理所有活动的会话，支持：
    - 创建/销毁会话
    - 按 session_id 查找会话
    - 清理过期会话
    """
    
    def __init__(self, default_timeout: int = 300):
        self._sessions: Dict[str, SessionContext] = {}
        self._default_timeout = default_timeout
        self._lock = threading.RLock()
    
    def create_session(self, 
                       session_id: Optional[str] = None,
                       user_id: Optional[str] = None,
                       timeout_seconds: Optional[int] = None) -> SessionContext:
        """
        创建新会话
        
        Args:
            session_id: 可选的会话ID，自动生成
            user_id: 可选的用户ID
            timeout_seconds: 超时时间秒数
            
        Returns:
            SessionContext: 新创建的会话
        """
        with self._lock:
            timeout = timeout_seconds or self._default_timeout
            session = SessionContext(
                session_id=session_id,
                user_id=user_id,
                timeout_seconds=timeout
            )
            
            self._sessions[session.session_id] = session
            return session
    
    def get_session(self, session_id: str) -> Optional[SessionContext]:
        """
        获取会话
        
        Args:
            session_id: 会话ID
            
        Returns:
            Optional[SessionContext]: 会话对象，如果不存在或过期返回 None
        """
        with self._lock:
            session = self._sessions.get(session_id)
            
            if session is None:
                return None
            
            if session.is_expired():
                del self._sessions[session_id]
                return None
            
            return session
    
    def get_or_create(self, session_id: str) -> SessionContext:
        """
        获取或创建会话
        
        Args:
            session_id: 会话ID
            
        Returns:
            SessionContext: 已存在或新创建的会话
        """
        with self._lock:
            session = self.get_session(session_id)
            
            if session is None:
                session = self.create_session(session_id=session_id)
            
            return session
    
    def remove_session(self, session_id: str) -> bool:
        """
        移除会话
        
        Args:
            session_id: 会话ID
            
        Returns:
            bool: 是否成功移除
        """
        with self._lock:
            if session_id in self._sessions:
                session = self._sessions[session_id]
                session.close()
                del self._sessions[session_id]
                return True
            return False
    
    def cleanup_expired(self) -> int:
        """
        清理过期会话
        
        Returns:
            int: 清理的会话数量
        """
        with self._lock:
            expired_ids = [
                sid for sid, session in self._sessions.items()
                if session.is_expired()
            ]
            
            for sid in expired_ids:
                session = self._sessions[sid]
                session.close()
                del self._sessions[sid]
            
            return len(expired_ids)
    
    def get_all_sessions(self) -> List[SessionContext]:
        """获取所有活动会话"""
        with self._lock:
            return list(self._sessions.values())
    
    def get_session_count(self) -> int:
        """获取活动会话数量"""
        with self._lock:
            return len(self._sessions)


_default_session_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """获取默认会话管理器（单例）"""
    global _default_session_manager
    
    if _default_session_manager is None:
        _default_session_manager = SessionManager()
    
    return _default_session_manager
