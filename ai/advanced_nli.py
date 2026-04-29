# -*- coding: utf-8 -*-
"""
高级安全 NLI 网关（v3.2 - 原子化事务预演与状态隔离


实现：
1. 状态隔离：使用 contextvars 替代单例模式
2. 事务预演：使用内存数据库进行真实的数据完整性验证
3. 领域事件：使用事件发布/订阅替代回调函数
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Tuple, Callable, TypeVar, Generic
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timedelta
import contextvars
import threading
import uuid
import copy
import logging

from .validation import (
    ValidationResult,
    ValidationError,
    OperationType,
    OperationSchema,
    SchemaRegistry,
    create_schema_registry
)

from .secure_nli import (
    ActionPlan,
    ActionCategory,
    ConfirmationRequest,
    ConfirmationStatus,
    DryRunExecutor,
    ResultFormatter
)

from .context import (
    SessionContext,
    SessionScope,
    get_current_session,
    set_current_session,
    SessionManager,
    get_session_manager,
    SessionStatus
)

from .events import (
    EventType,
    DomainEvent,
    ActionConfirmedEvent,
    ActionRejectedEvent,
    ActionExecutedEvent,
    ActionFailedEvent,
    DryRunCompletedEvent,
    ValidationFailedEvent,
    EventHandler,
    LambdaHandler,
    EventBus,
    get_event_bus,
    publish_event,
    on_event
)

from .dry_run import (
    TransactionalDryRunner,
    IntegrityCheckResult,
    ConstraintType,
    ConstraintViolation,
    TableSchema,
    create_student_schema
)


logger = logging.getLogger(__name__)


class AdvancedConfirmationRequest(ConfirmationRequest):
    """
    高级确认请求
    
    扩展了原始确认请求，添加：
    - 事务预演结果
    - 会话关联
    - 事件元数据
    """
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.integrity_result: Optional[IntegrityCheckResult] = None
        self.session_id: Optional[str] = None
        self.event_metadata: Dict[str, Any] = {}
    
    def to_dict(self) -> Dict[str, Any]:
        data = super().to_dict() if hasattr(super(), 'to_dict') else {}
        data.update({
            "session_id": self.session_id,
            "has_integrity_result": self.integrity_result is not None,
            "integrity_valid": self.integrity_result.is_valid if self.integrity_result else None,
        })
        if self.integrity_result:
            data["integrity_details"] = self.integrity_result.to_dict()
        return data


@dataclass
class AdvancedActionPlan(ActionPlan):
    """
    高级操作摘要
    
    扩展原始操作摘要，添加：
    - 事务预演结果
    - 数据完整性验证详情
    - 执行计划步骤
    """
    
    integrity_result: Optional[IntegrityCheckResult] = None
    execution_steps: List[str] = field(default_factory=list)
    preview_data: List[Dict[str, Any]] = field(default_factory=list)
    
    def to_markdown(self) -> str:
        """生成更详细的 Markdown，包含完整性验证结果
        """
        lines = [
            f"# 📋 操作摘要 (Action Plan)",
            f"",
            f"## 基本信息",
            f"- **计划ID:** {self.plan_id}",
            f"- **操作类型:** {self.operation_type.value}",
            f"- **操作分类:** {self.category.value}",
            f"- **创建时间:** {self.created_at.strftime('%Y-%m-%d %H:%M:%S')}",
            f"",
        ]
        
        if self.integrity_result:
            if self.integrity_result.is_valid:
                lines.append("## ✅ 数据完整性验证通过")
                lines.append("所有约束检查已通过，可以安全执行。")
                lines.append("")
            else:
                lines.append("## ❌ 数据完整性验证失败")
                lines.append(f"发现 {self.integrity_result.error_count} 个错误:")
                for err in self.integrity_result.get_error_messages():
                    lines.append(f"- **{err}**")
                lines.append("")
        
        lines.append("## 操作摘要")
        lines.append(self.operation_summary)
        lines.append("")
        
        if self.execution_steps:
            lines.append("## 📝 执行计划")
            for i, step in enumerate(self.execution_steps, 1):
                lines.append(f"{i}. {step}")
            lines.append("")
        
        if self.operation_details:
            lines.append("## 操作详情")
            for detail in self.operation_details:
                lines.append(f"- {detail}")
            lines.append("")
        
        if self.affected_records:
            lines.append("## 受影响记录")
            for record in self.affected_records:
                lines.append(f"- {record}")
            lines.append("")
        
        if self.integrity_result and self.integrity_result.warnings:
            lines.append("## ⚠️ 警告信息")
            for warning in self.integrity_result.warnings:
                lines.append(f"- {warning}")
            lines.append("")
        
        if self.risks:
            lines.append("## ⚠️ 风险提示")
            for risk in self.risks:
                lines.append(f"- **{risk}**")
            lines.append("")
        
        if self.requires_confirmation:
            lines.append("## 🔒 确认要求")
            lines.append(f"- **需要确认:** 是")
            lines.append(f"- **确认超时:** {self.confirmation_timeout_seconds} 秒")
            lines.append("")
            lines.append("**请确认是否执行此操作？**")
            lines.append("- 输入 `yes` / `确认` 执行")
            lines.append("- 输入 `no` / `取消` 放弃")
        
        return "\n".join(lines)


class AdvancedDryRunExecutor(DryRunExecutor):
    """
    高级试运行执行器
    
    扩展原始执行器，添加：
    - 内存数据库事务预演
    - 数据完整性验证
    - 事件发布
    """
    
    def __init__(self,
                 schema_registry: Optional[SchemaRegistry] = None,
                 service_interface: Optional[Any] = None,
                 event_bus: Optional[EventBus] = None):
        super().__init__(schema_registry, service_interface)
        self._event_bus = event_bus or get_event_bus()
        self._dry_runner: Optional[TransactionalDryRunner] = None
        self._existing_data: List[Dict[str, Any]] = []
    
    def _load_existing_data(self) -> List[Dict[str, Any]]:
        """从服务层加载现有数据"""
        if self._service is None:
            return []
        
        try:
            students = self._service.get_all_students()
            return [s.to_dict() for s in students]
        except Exception as e:
            logger.warning(f"Failed to load existing data: {e}")
            return []
    
    def _init_dry_runner(self) -> TransactionalDryRunner:
        """初始化事务预演器"""
        if self._dry_runner is None:
            self._existing_data = self._load_existing_data()
            self._dry_runner = TransactionalDryRunner()
            self._dry_runner.initialize(self._existing_data)
        return self._dry_runner
    
    def perform_transactional_dry_run(self,
                                     intent_type: Any,
                                     sanitized_data: Dict[str, Any]) -> Tuple[IntegrityCheckResult, AdvancedActionPlan]:
        """
        执行事务预演
        
        Args:
            intent_type: 意图类型
            sanitized_data: 清理后的数据
            
        Returns:
            Tuple[IntegrityCheckResult, AdvancedActionPlan]: 完整性检查结果和高级操作摘要
        """
        from ai.nlu import IntentType
        
        runner = self._init_dry_runner()
        
        plan = self.create_action_plan(
            intent_type=intent_type,
            params=sanitized_data,
            sanitized_data=sanitized_data
        )
        
        advanced_plan = AdvancedActionPlan(
            plan_id=plan.plan_id,
            intent_type=plan.intent_type,
            operation_type=plan.operation_type,
            category=plan.category,
            original_data=plan.original_data,
            sanitized_data=plan.sanitized_data,
            operation_summary=plan.operation_summary,
            operation_details=plan.operation_details,
            affected_records=plan.affected_records,
            risks=plan.risks,
            warnings=plan.warnings,
            requires_confirmation=plan.requires_confirmation
        )
        
        integrity_result: Optional[IntegrityCheckResult] = None
        
        try:
            start_event = DomainEvent(
                event_type=EventType.DRY_RUN_STARTED,
                metadata={
                    "plan_id": plan.plan_id,
                    "intent_type": str(intent_type),
                    "data_keys": list(sanitized_data.keys())
                }
            )
            self._event_bus.publish(start_event)
            
            if intent_type == IntentType.ADD_STUDENT:
                integrity_result = runner.dry_run_add_student(
                    student_id=sanitized_data.get("student_id", ""),
                    name=sanitized_data.get("name", ""),
                    age=sanitized_data.get("age"),
                    score=sanitized_data.get("score")
                )
            
            elif intent_type == IntentType.UPDATE_STUDENT:
                student_id = sanitized_data.get("student_id", "")
                updates = {}
                if "name" in sanitized_data:
                    updates["name"] = sanitized_data["name"]
                if "age" in sanitized_data:
                    updates["age"] = sanitized_data["age"]
                if "score" in sanitized_data:
                    updates["score"] = sanitized_data["score"]
                
                integrity_result = runner.dry_run_update_student(
                    student_id=student_id,
                    updates=updates
                )
            
            elif intent_type == IntentType.DELETE_STUDENT:
                integrity_result = runner.dry_run_delete_student(
                    student_id=sanitized_data.get("student_id", "")
                )
            
            else:
                integrity_result = IntegrityCheckResult(
                    plan_id=plan.plan_id,
                    is_valid=True
                )
                integrity_result.passed_constraints = ["跳过事务预演（读操作）"]
            
            advanced_plan.integrity_result = integrity_result
            advanced_plan.execution_steps = integrity_result.execution_plan
            advanced_plan.preview_data = integrity_result.affected_records_preview
            
            if integrity_result.warnings:
                advanced_plan.warnings.extend(integrity_result.warnings)
            
            complete_event = DryRunCompletedEvent(
                plan_id=plan.plan_id,
                is_valid=integrity_result.is_valid,
                validation_results=integrity_result.to_dict(),
                warnings=integrity_result.warnings.copy(),
                constraints_passed=integrity_result.passed_constraints.copy(),
                constraints_failed=[v.to_dict() for v in integrity_result.failed_constraints]
            )
            self._event_bus.publish(complete_event)
            
            return integrity_result, advanced_plan
            
        except Exception as e:
            logger.error(f"Transactional dry run failed: {e}")
            
            failed_event = DomainEvent(
                event_type=EventType.DRY_RUN_FAILED,
                metadata={
                    "plan_id": plan.plan_id,
                    "error": str(e)
                }
            )
            self._event_bus.publish(failed_event)
            
            integrity_result = IntegrityCheckResult(
                plan_id=plan.plan_id,
                is_valid=False
            )
            integrity_result.add_error(ConstraintViolation(
                constraint_type=ConstraintType.CHECK,
                constraint_name="dry_run_error",
                field_name="system",
                value=None,
                message=f"事务预演失败: {str(e)}",
                severity="error"
            ))
            
            advanced_plan.integrity_result = integrity_result
            return integrity_result, advanced_plan
    
    def close(self):
        """关闭资源"""
        if self._dry_runner:
            self._dry_runner.close()


class AdvancedSecureNLIGateway:
    """
    高级安全 NLI 网关
    
    实现：
    1. 状态隔离：使用 contextvars 管理会话状态
    2. 事务预演：内存数据库完整性验证
    3. 领域事件：事件驱动架构
    """
    
    def __init__(self,
                 student_service: Any,
                 iot_system: Optional[Any] = None,
                 llm_backend: Optional[Any] = None,
                 schema_registry: Optional[SchemaRegistry] = None,
                 event_bus: Optional[EventBus] = None,
                 session_manager: Optional[SessionManager] = None):
        
        self._service = student_service
        self._iot = iot_system
        self._llm = llm_backend
        
        self._schema_registry = schema_registry or create_schema_registry()
        self._event_bus = event_bus or get_event_bus()
        self._session_manager = session_manager or get_session_manager()
        
        self._dry_run_executor = AdvancedDryRunExecutor(
            self._schema_registry,
            student_service,
            self._event_bus
        )
        self._result_formatter = ResultFormatter(llm_backend)
        
        self._register_internal_handlers()
    
    def _register_internal_handlers(self):
        """注册内部事件处理器"""
        
        @on_event(EventType.ACTION_CONFIRMED)
        def on_action_confirmed(event: ActionConfirmedEvent):
            logger.info(f"Action confirmed: plan_id={event.plan_id}")
        
        @on_event(EventType.ACTION_REJECTED)
        def on_action_rejected(event: ActionRejectedEvent):
            logger.info(f"Action rejected: plan_id={event.plan_id}, reason={event.reason}")
        
        @on_event(EventType.DRY_RUN_COMPLETED)
        def on_dry_run_completed(event: DryRunCompletedEvent):
            status = "PASSED" if event.is_valid else "FAILED"
            logger.info(f"Dry-run {status}: plan_id={event.plan_id}")
    
    @property
    def schema_registry(self) -> SchemaRegistry:
        return self._schema_registry
    
    @property
    def dry_run_executor(self) -> AdvancedDryRunExecutor:
        return self._dry_run_executor
    
    @property
    def result_formatter(self) -> ResultFormatter:
        return self._result_formatter
    
    def get_or_create_session(self, session_id: Optional[str] = None) -> SessionContext:
        """
        获取或创建会话
        
        Args:
            session_id: 会话ID（可选）
            
        Returns:
            SessionContext: 会话上下文
        """
        if session_id:
            return self._session_manager.get_or_create(session_id)
        else:
            return self._session_manager.create_session()
    
    def get_current_session(self) -> Optional[SessionContext]:
        """获取当前线程的会话"""
        return get_current_session()
    
    def set_current_session(self, session: SessionContext) -> None:
        """设置当前线程的会话"""
        set_current_session(session)
    
    def clear_current_session(self) -> None:
        """清除当前线程的会话"""
        set_current_session(None)
    
    def has_pending_confirmation(self, session: Optional[SessionContext] = None) -> bool:
        """
        检查是否有待确认的请求
        
        Args:
            session: 会话上下文（可选，使用当前会话）
            
        Returns:
            bool: 是否有待确认
        """
        target_session = session or get_current_session()
        if target_session is None:
            return False
        return target_session.has_pending_confirmation
    
    def get_pending_request(self, session: Optional[SessionContext] = None) -> Optional[AdvancedConfirmationRequest]:
        """
        获取待确认的请求
        
        Args:
            session: 会话上下文
            
        Returns:
            Optional[AdvancedConfirmationRequest]: 待确认请求
        """
        target_session = session or get_current_session()
        if target_session is None:
            return None
        return target_session.pending_request
    
    def validate_parameters(self,
                            intent_type: Any,
                            params: Dict[str, Any]) -> Tuple[ValidationResult, Dict[str, Any]]:
        """校验参数"""
        validator = self._schema_registry.get_validator(intent_type)
        
        if validator is None:
            result = ValidationResult(
                is_valid=True,
                original_data=params.copy(),
                sanitized_data=params.copy()
            )
            return result, params.copy()
        
        result = validator.validate(params)
        
        if not result.is_valid:
            failed_event = ValidationFailedEvent(
                errors=[e.to_dict() for e in result.errors],
                original_data=params.copy()
            )
            self._event_bus.publish(failed_event)
        
        return result, result.sanitized_data
    
    def is_write_operation(self, intent_type: Any) -> bool:
        """检查是否为写操作"""
        return self._schema_registry.is_write_operation(intent_type)
    
    def requires_confirmation(self, intent_type: Any) -> bool:
        """检查是否需要确认"""
        return self._schema_registry.requires_confirmation(intent_type)
    
    def perform_advanced_dry_run(self,
                              intent_type: Any,
                              params: Dict[str, Any],
                              session: Optional[SessionContext] = None) -> Tuple[IntegrityCheckResult, AdvancedActionPlan]:
        """
        执行高级事务预演
        
        Args:
            intent_type: 意图类型
            params: 参数
            session: 会话上下文
            
        Returns:
            Tuple[IntegrityCheckResult, AdvancedActionPlan]: 预演结果
        """
        validation_result, sanitized_data = self.validate_parameters(intent_type, params)
        
        if not validation_result.is_valid:
            integrity_result = IntegrityCheckResult(
                plan_id=f"DRY-{uuid.uuid4().hex[:8].upper()}",
                is_valid=False
            )
            
            for err in validation_result.errors:
                integrity_result.add_error(ConstraintViolation(
                    constraint_type=ConstraintType.CHECK,
                    constraint_name=f"validation_{err.code or 'error'}",
                    field_name=err.field,
                    value=err.value,
                    message=err.message,
                    severity=err.severity.value
                ))
            
            plan = AdvancedActionPlan(
                plan_id=integrity_result.plan_id,
                intent_type=intent_type,
                operation_type=OperationType.VALIDATE,
                category=ActionCategory.WRITE,
                original_data=params,
                sanitized_data=sanitized_data,
                requires_confirmation=False,
                integrity_result=integrity_result
            )
            
            return integrity_result, plan
        
        return self._dry_run_executor.perform_transactional_dry_run(
            intent_type=intent_type,
            sanitized_data=sanitized_data
        )
    
    def create_advanced_confirmation(self,
                                        plan: AdvancedActionPlan,
                                        session: Optional[SessionContext] = None) -> AdvancedConfirmationRequest:
        """
        创建高级确认请求
        
        Args:
            plan: 高级操作摘要
            session: 会话上下文
            
        Returns:
            AdvancedConfirmationRequest: 确认请求
        """
        target_session = session or get_current_session()
        
        if plan.confirmation_timeout_seconds > 0:
            plan.expires_at = datetime.now() + timedelta(seconds=plan.confirmation_timeout_seconds)
        
        request = AdvancedConfirmationRequest(
            request_id=f"REQ-{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
            plan=plan,
            confirm_callback=None,
            reject_callback=None
        )
        request.integrity_result = plan.integrity_result
        
        if target_session:
            request.session_id = target_session.session_id
            target_session.set_pending_request(request)
        
        return request
    
    def confirm_operation(self,
                          session: Optional[SessionContext] = None) -> Tuple[bool, str, Optional[Any]]:
        """
        确认操作
        
        发布 ActionConfirmedEvent，由独立处理器执行
        
        Args:
            session: 会话上下文
            
        Returns:
            Tuple[bool, str, Optional[Any]]: (成功, 消息, 结果)
        """
        target_session = session or get_current_session()
        
        if target_session is None:
            return False, "没有活动的会话", None
        
        success, message, confirmed_request = target_session.confirm_pending()
        
        if not success:
            return False, message, None
        
        plan = confirmed_request.plan
        
        confirmed_event = ActionConfirmedEvent(
            plan_id=plan.plan_id,
            intent_type=plan.intent_type,
            operation_type=plan.operation_type,
            sanitized_data=plan.sanitized_data.copy(),
            affected_records=plan.affected_records.copy()
        )
        self._event_bus.publish(confirmed_event)
        
        try:
            result = self._execute_confirmed_action(plan)
            
            executed_event = ActionExecutedEvent(
                plan_id=plan.plan_id,
                result=result,
                execution_time_ms=0.0
            )
            self._event_bus.publish(executed_event)
            
            return True, "操作执行成功", result
            
        except Exception as e:
            failed_event = ActionFailedEvent(
                plan_id=plan.plan_id,
                error_message=str(e),
                error_details={"exception_type": type(e).__name__}
            )
            self._event_bus.publish(failed_event)
            
            return False, f"操作执行失败: {e}", None
    
    def reject_operation(self,
                          session: Optional[SessionContext] = None,
                          reason: str = "user_rejected") -> Tuple[bool, str]:
        """
        拒绝操作
        
        发布 ActionRejectedEvent
        
        Args:
            session: 会话上下文
            reason: 拒绝原因
            
        Returns:
            Tuple[bool, str]: (成功, 消息)
        """
        target_session = session or get_current_session()
        
        if target_session is None:
            return False, "没有活动的会话"
        
        pending = target_session.pending_request
        if pending:
            plan = pending.plan
            rejected_event = ActionRejectedEvent(
                plan_id=plan.plan_id,
                reason=reason
            )
            self._event_bus.publish(rejected_event)
        
        return target_session.reject_pending()
    
    def _execute_confirmed_action(self, plan: ActionPlan) -> Any:
        """
        执行已确认的操作
        
        由事件处理器调用，实现流程控制与业务逻辑分离
        
        Args:
            plan: 操作摘要
            
        Returns:
            Any: 执行结果
        """
        from ai.nlu import IntentType
        
        intent_type = plan.intent_type
        data = plan.sanitized_data
        
        if intent_type == IntentType.ADD_STUDENT:
            student_id = data.get("student_id", "")
            name = data.get("name", "")
            age = data.get("age")
            score = data.get("score")
            
            return self._service.add_student(
                student_id=student_id,
                name=name,
                age=age,
                score=score
            )
        
        elif intent_type == IntentType.UPDATE_STUDENT:
            student_id = data.get("student_id", "")
            updates = {}
            
            if "name" in data:
                updates["name"] = data["name"]
            if "age" in data:
                updates["age"] = data["age"]
            if "score" in data:
                updates["score"] = data["score"]
            
            return self._service.update_student(
                student_id=student_id,
                **updates
            )
        
        elif intent_type == IntentType.DELETE_STUDENT:
            student_id = data.get("student_id", "")
            return self._service.delete_student(student_id=student_id)
        
        else:
            raise ValueError(f"Unknown intent type for execution: {intent_type}")


class SessionScopeGateway:
    """
    带会话作用域的网关适配器
    
    提供便捷的上下文管理器使用方式：
    
    使用方式:
        with gateway.with_session(session_id="user-123") as g:
            integrity_result, plan = g.perform_advanced_dry_run(...)
            g.create_advanced_confirmation(plan)
            g.confirm_operation()
    """
    
    def __init__(self, gateway: AdvancedSecureNLIGateway):
        self._gateway = gateway
        self._session: Optional[SessionContext] = None
    
    def __enter__(self) -> 'SessionScopeGateway':
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        if self._session:
            self._gateway.clear_current_session()
            self._session = None
        return False
    
    def use_session(self, session_id: str) -> 'SessionScopeGateway':
        """
        使用指定的会话"""
        self._session = self._gateway.get_or_create_session(session_id)
        self._gateway.set_current_session(self._session)
        return self
    
    def use_new_session(self) -> 'SessionScopeGateway':
        """使用新会话"""
        self._session = self._gateway.get_or_create_session()
        self._gateway.set_current_session(self._session)
        return self
    
    @property
    def session(self) -> Optional[SessionContext]:
        return self._session
    
    @property
    def gateway(self) -> AdvancedSecureNLIGateway:
        return self._gateway


def create_advanced_gateway(
    student_service: Any,
    iot_system: Optional[Any] = None,
    llm_backend: Optional[Any] = None,
    schema_registry: Optional[SchemaRegistry] = None,
    event_bus: Optional[EventBus] = None,
    session_manager: Optional[SessionManager] = None
) -> AdvancedSecureNLIGateway:
    """
    创建高级安全网关的工厂函数
    
    Args:
        student_service: 学生服务
        iot_system: IoT 系统（可选）
        llm_backend: LLM 后端（可选）
        schema_registry: Schema 注册表（可选）
        event_bus: 事件总线（可选）
        session_manager: 会话管理器（可选）
        
    Returns:
        AdvancedSecureNLIGateway: 高级安全网关实例
    """
    return AdvancedSecureNLIGateway(
        student_service=student_service,
        iot_system=iot_system,
        llm_backend=llm_backend,
        schema_registry=schema_registry,
        event_bus=event_bus,
        session_manager=session_manager
    )
