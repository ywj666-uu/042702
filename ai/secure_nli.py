from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Tuple, Callable, TypeVar, Generic
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import json

from .validation import (
    ValidationResult,
    OperationType,
    OperationSchema,
    SchemaRegistry,
    create_schema_registry
)


class ConfirmationStatus(Enum):
    """确认状态"""
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class ActionCategory(Enum):
    """操作分类"""
    READ = "read"
    WRITE = "write"
    CRITICAL = "critical"


@dataclass
class ActionPlan:
    """操作摘要（试运行计划）"""
    plan_id: str
    intent_type: Any
    operation_type: OperationType
    category: ActionCategory
    
    original_data: Dict[str, Any] = field(default_factory=dict)
    sanitized_data: Dict[str, Any] = field(default_factory=dict)
    
    operation_summary: str = ""
    operation_details: List[str] = field(default_factory=list)
    affected_records: List[str] = field(default_factory=list)
    
    risks: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    
    requires_confirmation: bool = False
    confirmation_timeout_seconds: int = 60
    
    created_at: datetime = field(default_factory=datetime.now)
    expires_at: Optional[datetime] = None
    
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_markdown(self) -> str:
        """转换为 Markdown 格式"""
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
        
        lines.append("## 操作摘要")
        lines.append(self.operation_summary)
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
        
        if self.risks:
            lines.append("## ⚠️ 风险提示")
            for risk in self.risks:
                lines.append(f"- **{risk}**")
            lines.append("")
        
        if self.warnings:
            lines.append("## 📝 警告信息")
            for warning in self.warnings:
                lines.append(f"- {warning}")
            lines.append("")
        
        if self.requires_confirmation:
            lines.append("## 🔒 确认要求")
            lines.append(f"- **需要确认:** 是")
            lines.append(f"- **确认超时:** {self.confirmation_timeout_seconds} 秒")
            lines.append(f"")
            lines.append("**请确认是否执行此操作？**")
            lines.append("- 输入 `yes` / `确认` 执行")
            lines.append("- 输入 `no` / `取消` 放弃")
        
        return "\n".join(lines)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "plan_id": self.plan_id,
            "operation_type": self.operation_type.value,
            "category": self.category.value,
            "original_data": self.original_data,
            "sanitized_data": self.sanitized_data,
            "operation_summary": self.operation_summary,
            "operation_details": self.operation_details,
            "affected_records": self.affected_records,
            "risks": self.risks,
            "warnings": self.warnings,
            "requires_confirmation": self.requires_confirmation,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
        }


@dataclass
class ConfirmationRequest:
    """确认请求"""
    request_id: str
    plan: ActionPlan
    status: ConfirmationStatus = ConfirmationStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    confirmed_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    confirm_callback: Optional[Callable] = None
    reject_callback: Optional[Callable] = None
    timeout_callback: Optional[Callable] = None
    
    def confirm(self):
        """确认执行"""
        self.status = ConfirmationStatus.CONFIRMED
        self.confirmed_at = datetime.now()
        if self.confirm_callback:
            self.confirm_callback(self.plan)
    
    def reject(self):
        """拒绝执行"""
        self.status = ConfirmationStatus.REJECTED
        self.rejected_at = datetime.now()
        if self.reject_callback:
            self.reject_callback(self.plan)
    
    def cancel(self):
        """取消"""
        self.status = ConfirmationStatus.CANCELLED
    
    def is_expired(self) -> bool:
        """是否过期"""
        if self.plan.expires_at is None:
            return False
        return datetime.now() > self.plan.expires_at


class DryRunExecutor:
    """
    试运行执行器
    
    负责：
    1. 生成操作摘要 (Action Plan)
    2. 管理确认请求
    3. 执行确认后的操作
    """
    
    def __init__(self,
                 schema_registry: Optional[SchemaRegistry] = None,
                 service_interface: Optional[Any] = None):
        self._schema_registry = schema_registry or create_schema_registry()
        self._service = service_interface
        self._pending_requests: Dict[str, ConfirmationRequest] = {}
        self._plan_counter: int = 0
    
    @property
    def pending_request_count(self) -> int:
        """待处理请求数"""
        return len(self._pending_requests)
    
    def _generate_plan_id(self) -> str:
        """生成计划ID"""
        self._plan_counter += 1
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        return f"PLAN-{timestamp}-{self._plan_counter:04d}"
    
    def _generate_request_id(self) -> str:
        """生成请求ID"""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
        return f"REQ-{timestamp}"
    
    def create_action_plan(self,
                           intent_type: Any,
                           params: Dict[str, Any],
                           sanitized_data: Dict[str, Any],
                           validation_result: Optional[ValidationResult] = None) -> ActionPlan:
        """
        创建操作摘要
        
        Args:
            intent_type: 意图类型
            params: 原始参数
            sanitized_data: 清理后的数据
            validation_result: 校验结果
            
        Returns:
            ActionPlan: 操作摘要
        """
        schema = self._schema_registry.get_schema(intent_type)
        
        if schema is None:
            category = ActionCategory.READ
            operation_type = OperationType.READ
            requires_confirmation = False
        else:
            if schema.operation_type in [OperationType.CREATE, OperationType.UPDATE, OperationType.DELETE]:
                category = ActionCategory.WRITE
            elif schema.operation_type == OperationType.CRITICAL:
                category = ActionCategory.CRITICAL
            else:
                category = ActionCategory.READ
            
            operation_type = schema.operation_type
            requires_confirmation = schema.requires_confirmation
        
        plan_id = self._generate_plan_id()
        
        plan = ActionPlan(
            plan_id=plan_id,
            intent_type=intent_type,
            operation_type=operation_type,
            category=category,
            original_data=params.copy(),
            sanitized_data=sanitized_data.copy(),
            requires_confirmation=requires_confirmation
        )
        
        self._populate_plan_details(plan, intent_type, sanitized_data)
        
        return plan
    
    def _populate_plan_details(self, 
                                plan: ActionPlan,
                                intent_type: Any,
                                data: Dict[str, Any]):
        """填充操作摘要详情"""
        from ai.nlu import IntentType
        
        intent_descriptions = {
            IntentType.ADD_STUDENT: {
                "summary": "添加新学生记录",
                "details": lambda d: [
                    f"学号: {d.get('student_id', 'N/A')}",
                    f"姓名: {d.get('name', 'N/A')}",
                    f"年龄: {d.get('age', 'N/A')} 岁" if d.get('age') else None,
                    f"成绩: {d.get('score', 'N/A')} 分" if d.get('score') else None,
                ],
                "risks": ["新数据将被写入存储系统"],
                "affected": lambda d: [f"学生 {d.get('student_id', 'N/A')} ({d.get('name', 'N/A')})"],
            },
            IntentType.UPDATE_STUDENT: {
                "summary": "修改学生信息",
                "details": lambda d: [
                    f"学号: {d.get('student_id', 'N/A')}",
                    f"新姓名: {d['name']}" if d.get('name') else None,
                    f"新年龄: {d['age']} 岁" if d.get('age') else None,
                    f"新成绩: {d['score']} 分" if d.get('score') else None,
                ],
                "risks": ["现有数据将被覆盖", "请确认修改内容"],
                "affected": lambda d: [f"学生 {d.get('student_id', 'N/A')}"],
            },
            IntentType.DELETE_STUDENT: {
                "summary": "删除学生记录",
                "details": lambda d: [
                    f"学号: {d.get('student_id', 'N/A')}",
                    f"操作: 移至回收站（软删除）",
                ],
                "risks": [
                    "学生数据将被移至回收站",
                    "可在回收站中恢复",
                    "清空回收站后数据将永久删除"
                ],
                "affected": lambda d: [f"学生 {d.get('student_id', 'N/A')}"],
            },
        }
        
        intent_config = intent_descriptions.get(intent_type)
        
        if intent_config:
            plan.operation_summary = intent_config["summary"]
            
            details = intent_config["details"](data)
            plan.operation_details = [d for d in details if d is not None]
            
            plan.risks = intent_config["risks"]
            
            affected = intent_config["affected"](data)
            plan.affected_records = affected
        
        else:
            plan.operation_summary = f"执行操作: {intent_type.value}"
            plan.operation_details = [f"{k}: {v}" for k, v in data.items()]
    
    def create_confirmation_request(self,
                                     plan: ActionPlan,
                                     confirm_callback: Optional[Callable] = None,
                                     reject_callback: Optional[Callable] = None,
                                     timeout_callback: Optional[Callable] = None) -> ConfirmationRequest:
        """
        创建确认请求
        
        Args:
            plan: 操作摘要
            confirm_callback: 确认回调
            reject_callback: 拒绝回调
            timeout_callback: 超时回调
            
        Returns:
            ConfirmationRequest: 确认请求
        """
        request_id = self._generate_request_id()
        
        if plan.confirmation_timeout_seconds > 0:
            from datetime import timedelta
            plan.expires_at = datetime.now() + timedelta(seconds=plan.confirmation_timeout_seconds)
        
        request = ConfirmationRequest(
            request_id=request_id,
            plan=plan,
            confirm_callback=confirm_callback,
            reject_callback=reject_callback,
            timeout_callback=timeout_callback
        )
        
        self._pending_requests[request_id] = request
        
        return request
    
    def get_pending_request(self, request_id: str) -> Optional[ConfirmationRequest]:
        """获取待处理的确认请求"""
        return self._pending_requests.get(request_id)
    
    def confirm_request(self, request_id: str) -> Tuple[bool, str]:
        """
        确认执行请求
        
        Args:
            request_id: 请求ID
            
        Returns:
            Tuple[bool, str]: (是否成功, 消息)
        """
        request = self._pending_requests.get(request_id)
        
        if request is None:
            return False, f"确认请求不存在: {request_id}"
        
        if request.status != ConfirmationStatus.PENDING:
            return False, f"请求状态不是待确认: {request.status.value}"
        
        if request.is_expired():
            request.status = ConfirmationStatus.TIMEOUT
            if request.timeout_callback:
                request.timeout_callback()
            return False, "确认请求已超时"
        
        request.confirm()
        
        if request_id in self._pending_requests:
            del self._pending_requests[request_id]
        
        return True, "操作已确认执行"
    
    def reject_request(self, request_id: str) -> Tuple[bool, str]:
        """
        拒绝执行请求
        
        Args:
            request_id: 请求ID
            
        Returns:
            Tuple[bool, str]: (是否成功, 消息)
        """
        request = self._pending_requests.get(request_id)
        
        if request is None:
            return False, f"确认请求不存在: {request_id}"
        
        request.reject()
        
        if request_id in self._pending_requests:
            del self._pending_requests[request_id]
        
        return True, "操作已取消"
    
    def cleanup_expired_requests(self) -> int:
        """
        清理过期请求
        
        Returns:
            int: 清理的请求数
        """
        expired_ids = []
        
        for request_id, request in self._pending_requests.items():
            if request.is_expired():
                expired_ids.append(request_id)
                request.status = ConfirmationStatus.TIMEOUT
                if request.timeout_callback:
                    request.timeout_callback()
        
        for request_id in expired_ids:
            del self._pending_requests[request_id]
        
        return len(expired_ids)


class ResultFormatter:
    """
    查询结果格式化器
    
    负责：
    1. 将结构化数据转换为自然语言
    2. 使用 LLM 进行润色
    3. 保持数据准确性
    """
    
    def __init__(self, llm_backend: Optional[Any] = None):
        self._llm = llm_backend
        self._use_llm = llm_backend is not None
    
    def format_statistics(self, stats: Any) -> str:
        """
        格式化统计结果
        
        Args:
            stats: 统计数据对象
            
        Returns:
            str: 格式化后的文本
        """
        total = stats.total if hasattr(stats, 'total') else 0
        pass_count = int(total * stats.pass_rate / 100) if total > 0 else 0
        
        base_text = f"""📊 班级成绩统计
{'=' * 40}
👥 学生总数: {total} 人
📈 平均分: {stats.average_score:.1f} 分
🏆 最高分: {stats.max_score:.1f} 分
📉 最低分: {stats.min_score:.1f} 分
✅ 及格人数: {pass_count} 人
📊 及格率: {stats.pass_rate:.1f}%
"""
        
        if self._use_llm:
            return self._enhance_with_llm(base_text, "statistics", {"stats": stats})
        
        return base_text
    
    def format_student_info(self, student: Any) -> str:
        """
        格式化学生信息
        
        Args:
            student: 学生 DTO
            
        Returns:
            str: 格式化后的文本
        """
        lines = [
            f"📋 学生信息",
            f"{'-' * 30}",
            f"学号: {student.student_id}",
            f"姓名: {student.name}",
        ]
        
        if student.age is not None:
            lines.append(f"年龄: {student.age} 岁")
        
        if student.score is not None:
            lines.append(f"成绩: {student.score:.1f} 分")
        
        if student.created_at:
            lines.append(f"创建时间: {student.created_at.strftime('%Y-%m-%d %H:%M')}")
        
        if student.updated_at:
            lines.append(f"更新时间: {student.updated_at.strftime('%Y-%m-%d %H:%M')}")
        
        base_text = "\n".join(lines)
        
        if self._use_llm:
            return self._enhance_with_llm(base_text, "student_info", {"student": student})
        
        return base_text
    
    def format_failing_students(self, students: List[Any], threshold: float = 60.0) -> str:
        """
        格式化不及格学生列表
        
        Args:
            students: 学生列表
            threshold: 及格线
            
        Returns:
            str: 格式化后的文本
        """
        if not students:
            base_text = f"🎉 恭喜！没有学生成绩低于 {threshold} 分。"
            if self._use_llm:
                return self._enhance_with_llm(base_text, "no_failing", {})
            return base_text
        
        lines = [
            f"⚠️ 成绩低于 {threshold} 分的学生 ({len(students)} 人)",
            f"{'=' * 50}",
        ]
        
        for s in students:
            score_str = f"{s.score:.1f} 分" if s.score else "暂无成绩"
            lines.append(f"• {s.student_id} - {s.name}: {score_str}")
        
        lines.append("")
        lines.append("💡 建议与这些学生沟通，了解学习困难并提供帮助。")
        
        base_text = "\n".join(lines)
        
        if self._use_llm:
            return self._enhance_with_llm(
                base_text, 
                "failing_students", 
                {"students": students, "threshold": threshold}
            )
        
        return base_text
    
    def format_rankings(self, students: List[Any], top_n: int = 10, descending: bool = True) -> str:
        """
        格式化排名列表
        
        Args:
            students: 学生列表
            top_n: 显示数量
            descending: 是否降序
            
        Returns:
            str: 格式化后的文本
        """
        order = "前" if descending else "后"
        
        lines = [
            f"🏆 成绩排名 {order}{len(students)} 名",
            f"{'=' * 50}",
        ]
        
        for i, s in enumerate(students, 1):
            score_str = f"{s.score:.1f} 分" if s.score else "暂无成绩"
            lines.append(f"{i}. {s.student_id} - {s.name}: {score_str}")
        
        base_text = "\n".join(lines)
        
        if self._use_llm:
            return self._enhance_with_llm(
                base_text,
                "rankings",
                {"students": students, "top_n": top_n, "descending": descending}
            )
        
        return base_text
    
    def format_diagnosis(self, diagnosis: Any) -> str:
        """
        格式化诊断报告
        
        Args:
            diagnosis: 诊断对象
            
        Returns:
            str: 格式化后的文本
        """
        return diagnosis.to_markdown()
    
    def format_attendance_report(self, report: str) -> str:
        """
        格式化考勤报告
        
        Args:
            report: 原始报告文本
            
        Returns:
            str: 格式化后的文本（可能经过 LLM 润色）
        """
        if self._use_llm:
            return self._enhance_with_llm(report, "attendance", {})
        
        return report
    
    def _enhance_with_llm(self, 
                           base_text: str, 
                           format_type: str,
                           context: Dict[str, Any]) -> str:
        """
        使用 LLM 增强输出
        
        Args:
            base_text: 基础文本
            format_type: 格式化类型
            context: 上下文数据
            
        Returns:
            str: 增强后的文本
        """
        if not self._llm:
            return base_text
        
        try:
            system_prompt = f"""你是一位专业的教育数据分析员。你的任务是将结构化的数据报告用自然、友好的中文重新表述。

要求：
1. 保持所有原始数据的准确性，不要修改任何数字
2. 用更自然、更人性化的语言表述
3. 可以添加适当的教育洞察和建议
4. 保持专业但友好的语气
5. 保留原始的表情符号和分隔线风格

当前任务类型: {format_type}

原始数据：
{base_text}

请重新表述："""
            
            response = self._llm.chat_single(
                user_message="请基于上述原始数据，生成自然友好的报告。",
                system_prompt=system_prompt
            )
            
            return response.content
        
        except Exception:
            return base_text


class SecureNLIGateway:
    """
    安全 NLI 网关
    
    实现：
    1. 参数校验中间件
    2. Dry-Run 试运行机制
    3. 读写接口分离
    4. 查询结果润色
    """
    
    def __init__(self,
                 student_service: Any,
                 iot_system: Optional[Any] = None,
                 llm_backend: Optional[Any] = None,
                 schema_registry: Optional[SchemaRegistry] = None):
        
        self._service = student_service
        self._iot = iot_system
        self._llm = llm_backend
        
        self._schema_registry = schema_registry or create_schema_registry()
        self._dry_run_executor = DryRunExecutor(self._schema_registry, student_service)
        self._result_formatter = ResultFormatter(llm_backend)
        
        self._last_request: Optional[ConfirmationRequest] = None
    
    @property
    def schema_registry(self) -> SchemaRegistry:
        return self._schema_registry
    
    @property
    def dry_run_executor(self) -> DryRunExecutor:
        return self._dry_run_executor
    
    @property
    def result_formatter(self) -> ResultFormatter:
        return self._result_formatter
    
    @property
    def last_confirmation_request(self) -> Optional[ConfirmationRequest]:
        return self._last_request
    
    def validate_parameters(self, 
                            intent_type: Any,
                            params: Dict[str, Any]) -> Tuple[ValidationResult, Dict[str, Any]]:
        """
        校验参数
        
        Args:
            intent_type: 意图类型
            params: 原始参数
            
        Returns:
            Tuple[ValidationResult, Dict[str, Any]]: (校验结果, 清理后的数据)
        """
        validator = self._schema_registry.get_validator(intent_type)
        
        if validator is None:
            result = ValidationResult(
                is_valid=True,
                original_data=params.copy(),
                sanitized_data=params.copy()
            )
            return result, params.copy()
        
        result = validator.validate(params)
        return result, result.sanitized_data
    
    def is_write_operation(self, intent_type: Any) -> bool:
        """检查是否为写操作"""
        return self._schema_registry.is_write_operation(intent_type)
    
    def requires_confirmation(self, intent_type: Any) -> bool:
        """检查是否需要确认"""
        return self._schema_registry.requires_confirmation(intent_type)
    
    def create_action_plan(self,
                           intent_type: Any,
                           params: Dict[str, Any],
                           sanitized_data: Dict[str, Any],
                           validation_result: Optional[ValidationResult] = None) -> ActionPlan:
        """创建操作摘要"""
        return self._dry_run_executor.create_action_plan(
            intent_type=intent_type,
            params=params,
            sanitized_data=sanitized_data,
            validation_result=validation_result
        )
    
    def create_confirmation_request(self,
                                     plan: ActionPlan,
                                     confirm_callback: Optional[Callable] = None,
                                     reject_callback: Optional[Callable] = None) -> ConfirmationRequest:
        """创建确认请求"""
        request = self._dry_run_executor.create_confirmation_request(
            plan=plan,
            confirm_callback=confirm_callback,
            reject_callback=reject_callback
        )
        self._last_request = request
        return request
    
    def confirm_last_request(self) -> Tuple[bool, str]:
        """确认最后一个请求"""
        if self._last_request is None:
            return False, "没有待确认的请求"
        
        return self._dry_run_executor.confirm_request(self._last_request.request_id)
    
    def reject_last_request(self) -> Tuple[bool, str]:
        """拒绝最后一个请求"""
        if self._last_request is None:
            return False, "没有待确认的请求"
        
        return self._dry_run_executor.reject_request(self._last_request.request_id)
    
    def has_pending_confirmation(self) -> bool:
        """是否有待确认的请求"""
        return (self._last_request is not None and 
                self._last_request.status == ConfirmationStatus.PENDING)
