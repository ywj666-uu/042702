# -*- coding: utf-8 -*-
"""
领域事件模块

实现事件驱动架构，替代回调函数机制：
- 定义领域事件类型
- 事件发布/订阅机制
- 事件处理器注册
- 异步事件处理
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Callable, TypeVar, Generic, Type
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import threading
import uuid
import logging
from collections import defaultdict


T = TypeVar('T')
E = TypeVar('E', bound='DomainEvent')


logger = logging.getLogger(__name__)


class EventType(Enum):
    """事件类型枚举"""
    ACTION_CONFIRMED = "action_confirmed"
    ACTION_REJECTED = "action_rejected"
    ACTION_TIMED_OUT = "action_timed_out"
    ACTION_EXECUTED = "action_executed"
    ACTION_FAILED = "action_failed"
    
    DRY_RUN_STARTED = "dry_run_started"
    DRY_RUN_COMPLETED = "dry_run_completed"
    DRY_RUN_FAILED = "dry_run_failed"
    
    VALIDATION_PASSED = "validation_passed"
    VALIDATION_FAILED = "validation_failed"
    
    SESSION_CREATED = "session_created"
    SESSION_CLOSED = "session_closed"
    SESSION_EXPIRED = "session_expired"
    
    INTENT_RECOGNIZED = "intent_recognized"
    INTENT_UNKNOWN = "intent_unknown"


@dataclass
class DomainEvent(ABC):
    """
    领域事件基类
    
    所有领域事件都应该继承此类
    """
    
    event_id: str = field(default_factory=lambda: f"EVT-{uuid.uuid4().hex[:12].upper()}")
    event_type: EventType = field(default=EventType.ACTION_CONFIRMED)
    timestamp: datetime = field(default_factory=datetime.now)
    source: str = "ai_nli"
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "source": self.source,
            "metadata": self.metadata.copy(),
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DomainEvent':
        """从字典创建事件"""
        event_type = EventType(data.get("event_type", "action_confirmed"))
        timestamp = None
        if data.get("timestamp"):
            try:
                timestamp = datetime.fromisoformat(data["timestamp"])
            except:
                pass
        
        return cls(
            event_id=data.get("event_id"),
            event_type=event_type,
            timestamp=timestamp,
            source=data.get("source", "ai_nli"),
            metadata=data.get("metadata", {})
        )


@dataclass
class ActionConfirmedEvent(DomainEvent):
    """
    操作确认事件
    
    当用户确认执行操作时发布
    """
    
    event_type: EventType = EventType.ACTION_CONFIRMED
    
    plan_id: str = ""
    intent_type: Any = None
    operation_type: Any = None
    sanitized_data: Dict[str, Any] = field(default_factory=dict)
    affected_records: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        data = super().to_dict()
        data.update({
            "plan_id": self.plan_id,
            "intent_type": str(self.intent_type) if self.intent_type else None,
            "operation_type": str(self.operation_type) if self.operation_type else None,
            "sanitized_data": self.sanitized_data.copy(),
            "affected_records": self.affected_records.copy(),
        })
        return data


@dataclass
class ActionRejectedEvent(DomainEvent):
    """
    操作拒绝事件
    
    当用户拒绝执行操作时发布
    """
    
    event_type: EventType = EventType.ACTION_REJECTED
    
    plan_id: str = ""
    reason: str = "user_rejected"


@dataclass
class ActionExecutedEvent(DomainEvent):
    """
    操作执行完成事件
    
    当操作成功执行后发布
    """
    
    event_type: EventType = EventType.ACTION_EXECUTED
    
    plan_id: str = ""
    result: Any = None
    execution_time_ms: float = 0.0


@dataclass
class ActionFailedEvent(DomainEvent):
    """
    操作失败事件
    
    当操作执行失败时发布
    """
    
    event_type: EventType = EventType.ACTION_FAILED
    
    plan_id: str = ""
    error_message: str = ""
    error_details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DryRunCompletedEvent(DomainEvent):
    """
    试运行完成事件
    
    当 Dry-Run 完成时发布，包含完整性验证结果
    """
    
    event_type: EventType = EventType.DRY_RUN_COMPLETED
    
    plan_id: str = ""
    is_valid: bool = True
    validation_results: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    constraints_passed: List[str] = field(default_factory=list)
    constraints_failed: List[str] = field(default_factory=dict)


@dataclass
class ValidationFailedEvent(DomainEvent):
    """
    验证失败事件
    
    当参数校验失败时发布
    """
    
    event_type: EventType = EventType.VALIDATION_FAILED
    
    errors: List[Dict[str, Any]] = field(default_factory=list)
    original_data: Dict[str, Any] = field(default_factory=dict)


class EventHandler(ABC, Generic[E]):
    """
    事件处理器基类
    
    所有事件处理器都应该继承此类
    """
    
    @abstractmethod
    def can_handle(self, event: E) -> bool:
        """
        检查是否能处理该事件
        
        Args:
            event: 事件对象
            
        Returns:
            bool: 是否能处理
        """
        pass
    
    @abstractmethod
    def handle(self, event: E) -> None:
        """
        处理事件
        
        Args:
            event: 事件对象
        """
        pass


class LambdaHandler(EventHandler[E]):
    """
    Lambda 事件处理器
    
    使用函数式方式创建处理器
    """
    
    def __init__(self, 
                 handler_func: Callable[[E], None],
                 event_types: Optional[List[EventType]] = None):
        self._handler = handler_func
        self._event_types = event_types
    
    def can_handle(self, event: E) -> bool:
        if self._event_types is None:
            return True
        return event.event_type in self._event_types
    
    def handle(self, event: E) -> None:
        self._handler(event)


class EventBus:
    """
    事件总线
    
    负责事件的发布和订阅，支持：
    - 同步事件发布
    - 异步事件发布（线程池）
    - 事件过滤
    - 事件优先级
    """
    
    def __init__(self):
        self._handlers: Dict[EventType, List[EventHandler]] = defaultdict(list)
        self._global_handlers: List[EventHandler] = []
        self._lock = threading.RLock()
        self._async_executor: Optional[Any] = None
    
    def subscribe(self, 
                  handler: EventHandler[E],
                  event_types: Optional[List[EventType]] = None) -> None:
        """
        订阅事件
        
        Args:
            handler: 事件处理器
            event_types: 要订阅的事件类型列表，None 表示订阅所有事件
        """
        with self._lock:
            if event_types is None:
                self._global_handlers.append(handler)
                logger.debug(f"Subscribed global handler: {handler}")
            else:
                for event_type in event_types:
                    self._handlers[event_type].append(handler)
                logger.debug(f"Subscribed handler for events: {[t.value for t in event_types]}")
    
    def unsubscribe(self, 
                    handler: EventHandler[E],
                    event_types: Optional[List[EventType]] = None) -> bool:
        """
        取消订阅
        
        Args:
            handler: 事件处理器
            event_types: 事件类型列表
            
        Returns:
            bool: 是否成功取消订阅
        """
        with self._lock:
            removed = False
            
            if event_types is None:
                if handler in self._global_handlers:
                    self._global_handlers.remove(handler)
                    removed = True
            else:
                for event_type in event_types:
                    if handler in self._handlers[event_type]:
                        self._handlers[event_type].remove(handler)
                        removed = True
            
            return removed
    
    def publish(self, event: DomainEvent, synchronous: bool = True) -> None:
        """
        发布事件
        
        Args:
            event: 事件对象
            synchronous: 是否同步发布
        """
        logger.debug(f"Publishing event: {event.event_type.value} (ID: {event.event_id})")
        
        handlers_to_call = []
        
        with self._lock:
            handlers_to_call.extend(self._global_handlers)
            
            if event.event_type in self._handlers:
                handlers_to_call.extend(self._handlers[event.event_type])
        
        for handler in handlers_to_call:
            try:
                if handler.can_handle(event):
                    logger.debug(f"Handler {handler} handling event {event.event_id}")
                    
                    if synchronous:
                        handler.handle(event)
                    else:
                        self._publish_async(handler, event)
                        
            except Exception as e:
                logger.error(f"Error handling event {event.event_id}: {e}")
    
    def _publish_async(self, handler: EventHandler, event: DomainEvent) -> None:
        """异步发布事件"""
        try:
            import concurrent.futures
            
            if self._async_executor is None:
                self._async_executor = concurrent.futures.ThreadPoolExecutor(max_workers=2)
            
            self._async_executor.submit(handler.handle, event)
            
        except ImportError:
            handler.handle(event)
    
    def publish_sync(self, event: DomainEvent) -> None:
        """同步发布事件（别名）"""
        self.publish(event, synchronous=True)
    
    def publish_async(self, event: DomainEvent) -> None:
        """异步发布事件"""
        self.publish(event, synchronous=False)
    
    def clear(self) -> None:
        """清空所有处理器"""
        with self._lock:
            self._handlers.clear()
            self._global_handlers.clear()


_default_event_bus: Optional[EventBus] = None


def get_event_bus() -> EventBus:
    """获取默认事件总线（单例）"""
    global _default_event_bus
    
    if _default_event_bus is None:
        _default_event_bus = EventBus()
    
    return _default_event_bus


def publish_event(event: DomainEvent, synchronous: bool = True) -> None:
    """
    发布事件到默认事件总线
    
    Args:
        event: 事件对象
        synchronous: 是否同步
    """
    bus = get_event_bus()
    bus.publish(event, synchronous)


def subscribe_handler(handler: EventHandler, 
                      event_types: Optional[List[EventType]] = None) -> None:
    """
    订阅处理器到默认事件总线
    
    Args:
        handler: 事件处理器
        event_types: 事件类型列表
    """
    bus = get_event_bus()
    bus.subscribe(handler, event_types)


class EventHandlerDecorator:
    """
    事件处理器装饰器
    
    使用方式:
        @on_event(EventType.ACTION_CONFIRMED)
        def handle_confirm(event: ActionConfirmedEvent):
            ...
    """
    
    def __init__(self, *event_types: EventType):
        self._event_types = list(event_types) if event_types else None
    
    def __call__(self, func: Callable[[DomainEvent], None]) -> Callable:
        handler = LambdaHandler(func, self._event_types)
        subscribe_handler(handler, self._event_types)
        return func


on_event = EventHandlerDecorator
