from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Tuple, Callable, Union
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import json
import threading

from .llm import LLMBackend, MockLLMBackend, ChatMessage
from .nlu import (
    NLUEngine,
    SimpleNLUEngine,
    IntentType,
    IntentResult,
    EntityType
)
from .validation import (
    ValidationResult,
    ValidationException,
    SchemaRegistry,
    create_schema_registry,
    OperationType
)
from .secure_nli import (
    SecureNLIGateway,
    ActionPlan,
    ConfirmationRequest,
    ConfirmationStatus,
    ResultFormatter
)
from services import StudentService, StudentDTO, StatisticsDTO
from iot import (
    SmartCardSystem,
    AttendanceRecord,
    EventType
)


class MessageRole(Enum):
    """消息角色"""
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ResponseType(Enum):
    """响应类型"""
    TEXT = "text"
    ACTION = "action"
    QUESTION = "question"
    ERROR = "error"
    CONFIRMATION_REQUIRED = "confirmation_required"


@dataclass
class Message:
    """对话消息"""
    role: MessageRole
    content: str
    timestamp: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class NLIResponse:
    """自然语言交互响应"""
    response_type: ResponseType
    content: str
    intent_result: Optional[IntentResult] = None
    action_params: Dict[str, Any] = field(default_factory=dict)
    follow_up_questions: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    confirmation_request: Optional[ConfirmationRequest] = None
    action_plan: Optional[ActionPlan] = None
    validation_result: Optional[ValidationResult] = None


@dataclass
class ConversationHistory:
    """对话历史"""
    conversation_id: str
    messages: List[Message] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    last_updated: datetime = field(default_factory=datetime.now)
    
    def add_message(self, message: Message):
        """添加消息"""
        self.messages.append(message)
        self.last_updated = datetime.now()
    
    def get_recent_messages(self, count: int = 10) -> List[Message]:
        """获取最近的消息"""
        return self.messages[-count:]
    
    def to_llm_messages(self, count: int = 10) -> List[ChatMessage]:
        """转换为 LLM 消息格式"""
        role_mapping = {
            MessageRole.SYSTEM: "system",
            MessageRole.USER: "user",
            MessageRole.ASSISTANT: "assistant",
        }
        
        return [
            ChatMessage(
                role=role_mapping.get(msg.role, "user"),
                content=msg.content
            )
            for msg in self.get_recent_messages(count)
        ]


class ConversationManager:
    """对话管理器"""
    
    def __init__(self, max_history: int = 50):
        self._conversations: Dict[str, ConversationHistory] = {}
        self._max_history = max_history
        self._lock = threading.Lock()
    
    def get_or_create(self, conversation_id: str) -> ConversationHistory:
        """获取或创建对话"""
        with self._lock:
            if conversation_id not in self._conversations:
                self._conversations[conversation_id] = ConversationHistory(
                    conversation_id=conversation_id
                )
            return self._conversations[conversation_id]
    
    def add_user_message(self, conversation_id: str, content: str) -> Message:
        """添加用户消息"""
        conv = self.get_or_create(conversation_id)
        message = Message(
            role=MessageRole.USER,
            content=content
        )
        conv.add_message(message)
        return message
    
    def add_assistant_message(self, conversation_id: str, content: str, 
                                metadata: Optional[Dict[str, Any]] = None) -> Message:
        """添加助手消息"""
        conv = self.get_or_create(conversation_id)
        message = Message(
            role=MessageRole.ASSISTANT,
            content=content,
            metadata=metadata or {}
        )
        conv.add_message(message)
        return message
    
    def clear_conversation(self, conversation_id: str):
        """清除对话"""
        with self._lock:
            if conversation_id in self._conversations:
                del self._conversations[conversation_id]


class SecureNaturalLanguageInterface:
    """
    安全自然语言交互接口
    
    实现：
    1. 强类型参数校验
    2. Dry-Run 试运行机制
    3. 读写接口物理分离
    4. 查询结果 LLM 润色
    """
    
    READ_INTENTS = {
        IntentType.QUERY_STUDENT,
        IntentType.QUERY_STATISTICS,
        IntentType.QUERY_FAILING,
        IntentType.QUERY_SCORE_RANK,
        IntentType.GET_DIAGNOSIS,
        IntentType.GET_ADVICE,
        IntentType.QUERY_ATTENDANCE,
        IntentType.VIEW_AUDIT_LOG,
        IntentType.VIEW_RECYCLE_BIN,
        IntentType.SHOW_MENU,
        IntentType.HELP,
    }
    
    WRITE_INTENTS = {
        IntentType.ADD_STUDENT,
        IntentType.UPDATE_STUDENT,
        IntentType.DELETE_STUDENT,
    }
    
    CRITICAL_INTENTS = {
        IntentType.DELETE_STUDENT,
    }
    
    def __init__(self,
                 student_service: Optional[StudentService] = None,
                 iot_system: Optional[SmartCardSystem] = None,
                 llm_backend: Optional[LLMBackend] = None,
                 nlu_engine: Optional[NLUEngine] = None,
                 conversation_manager: Optional[ConversationManager] = None,
                 schema_registry: Optional[SchemaRegistry] = None):
        
        self._service = student_service or StudentService()
        self._iot = iot_system
        self._llm = llm_backend or MockLLMBackend()
        self._nlu = nlu_engine or SimpleNLUEngine()
        self._conv_manager = conversation_manager or ConversationManager()
        
        self._schema_registry = schema_registry or create_schema_registry()
        self._secure_gateway = SecureNLIGateway(
            student_service=self._service,
            iot_system=self._iot,
            llm_backend=self._llm,
            schema_registry=self._schema_registry
        )
        
        self._formatter = self._secure_gateway.result_formatter
        
        self._pending_confirmation: Optional[ConfirmationRequest] = None
    
    @property
    def secure_gateway(self) -> SecureNLIGateway:
        return self._secure_gateway
    
    @property
    def has_pending_confirmation(self) -> bool:
        """是否有待确认的请求"""
        if self._pending_confirmation:
            return self._pending_confirmation.status == ConfirmationStatus.PENDING
        return False
    
    @property
    def pending_confirmation(self) -> Optional[ConfirmationRequest]:
        """待确认的请求"""
        return self._pending_confirmation
    
    def confirm_last_action(self) -> Tuple[bool, str, Optional[NLIResponse]]:
        """
        确认最后一个操作
        
        Returns:
            Tuple[bool, str, Optional[NLIResponse]]: (成功, 消息, 执行结果)
        """
        if not self._pending_confirmation:
            return False, "没有待确认的操作", None
        
        if self._pending_confirmation.status != ConfirmationStatus.PENDING:
            return False, f"操作状态不是待确认: {self._pending_confirmation.status.value}", None
        
        plan = self._pending_confirmation.plan
        
        try:
            response = self._execute_write_operation(plan.intent_type, plan.sanitized_data)
            
            self._pending_confirmation.confirm()
            self._pending_confirmation = None
            
            return True, "操作已执行", response
        
        except Exception as e:
            return False, f"执行操作时出错: {str(e)}", None
    
    def reject_last_action(self) -> Tuple[bool, str]:
        """
        拒绝最后一个操作
        
        Returns:
            Tuple[bool, str]: (成功, 消息)
        """
        if not self._pending_confirmation:
            return False, "没有待确认的操作"
        
        self._pending_confirmation.reject()
        self._pending_confirmation = None
        
        return True, "操作已取消"
    
    def process(self, 
                user_input: str,
                conversation_id: str = "default",
                use_llm: bool = True) -> NLIResponse:
        """
        处理用户输入
        
        安全处理流程：
        1. NLU 解析意图
        2. 判断是读操作还是写操作
        3. 读操作：参数校验 → 直接执行 → LLM 润色结果
        4. 写操作：参数校验 → 创建 Action Plan → 请求用户确认
        
        Args:
            user_input: 用户自然语言输入
            conversation_id: 对话ID
            use_llm: 是否使用 LLM
            
        Returns:
            NLIResponse: 处理结果
        """
        if self.has_pending_confirmation:
            return self._handle_confirmation_response(user_input)
        
        self._conv_manager.add_user_message(conversation_id, user_input)
        
        intent_result = self._nlu.parse(user_input)
        
        intent_type = intent_result.intent_type
        
        if intent_type in self.READ_INTENTS:
            return self._process_read_operation(intent_result, conversation_id, use_llm)
        
        elif intent_type in self.WRITE_INTENTS:
            return self._process_write_operation(intent_result, conversation_id, use_llm)
        
        elif intent_type == IntentType.UNKNOWN:
            if use_llm:
                try:
                    response = self._llm.chat_single(
                        user_message=user_input,
                        system_prompt=self._get_system_prompt()
                    )
                    
                    nli_response = NLIResponse(
                        response_type=ResponseType.TEXT,
                        content=response.content,
                        intent_result=intent_result
                    )
                    
                    self._conv_manager.add_assistant_message(
                        conversation_id,
                        response.content,
                        {"from_llm": True}
                    )
                    
                    return nli_response
                except Exception:
                    pass
            
            return NLIResponse(
                response_type=ResponseType.QUESTION,
                content="抱歉，我不太理解您的意思。您可以尝试：\n- 查询学生信息\n- 查看成绩统计\n- 查看不及格学生\n- 生成学习诊断",
                intent_result=intent_result,
                follow_up_questions=[
                    "您想查询哪个学生的信息？",
                    "需要我显示菜单吗？"
                ]
            )
        
        else:
            return NLIResponse(
                response_type=ResponseType.QUESTION,
                content=f"此操作 ({intent_type.value}) 暂不支持通过自然语言执行。请使用菜单功能。",
                intent_result=intent_result
            )
    
    def _handle_confirmation_response(self, user_input: str) -> NLIResponse:
        """处理确认响应"""
        user_input_lower = user_input.lower().strip()
        
        confirm_keywords = {"确认", "是", "yes", "y", "执行", "好的"}
        reject_keywords = {"取消", "不", "no", "n", "放弃", "算了"}
        
        is_confirm = any(kw in user_input_lower for kw in confirm_keywords)
        is_reject = any(kw in user_input_lower for kw in reject_keywords)
        
        if is_confirm:
            success, message, response = self.confirm_last_action()
            if success and response:
                return response
            return NLIResponse(
                response_type=ResponseType.ERROR,
                content=message
            )
        
        elif is_reject:
            success, message = self.reject_last_action()
            return NLIResponse(
                response_type=ResponseType.TEXT,
                content=message
            )
        
        else:
            plan = self._pending_confirmation.plan
            return NLIResponse(
                response_type=ResponseType.CONFIRMATION_REQUIRED,
                content=f"请确认是否执行此操作：\n\n{plan.to_markdown()}\n\n请输入 '确认' 或 '取消'。",
                action_plan=plan,
                confirmation_request=self._pending_confirmation
            )
    
    def _process_read_operation(self,
                                  intent_result: IntentResult,
                                  conversation_id: str,
                                  use_llm: bool) -> NLIResponse:
        """
        处理读操作
        
        流程：参数校验 → 执行查询 → LLM 润色结果
        """
        intent_type = intent_result.intent_type
        params = intent_result.execution_params
        
        validation_result, sanitized_data = self._secure_gateway.validate_parameters(
            intent_type, params
        )
        
        if not validation_result.is_valid:
            error_messages = "\n  - ".join([str(e) for e in validation_result.errors])
            return NLIResponse(
                response_type=ResponseType.ERROR,
                content=f"参数校验失败：\n  - {error_messages}",
                intent_result=intent_result,
                validation_result=validation_result
            )
        
        try:
            response = self._execute_read_operation(intent_type, sanitized_data, use_llm)
            response.intent_result = intent_result
            response.validation_result = validation_result
            
            self._conv_manager.add_assistant_message(
                conversation_id,
                response.content,
                {"intent": intent_type.value, "operation_type": "read"}
            )
            
            return response
        
        except Exception as e:
            return NLIResponse(
                response_type=ResponseType.ERROR,
                content=f"执行查询时出错: {str(e)}",
                intent_result=intent_result
            )
    
    def _process_write_operation(self,
                                   intent_result: IntentResult,
                                   conversation_id: str,
                                   use_llm: bool) -> NLIResponse:
        """
        处理写操作
        
        流程：参数校验 → 创建 Action Plan → 请求用户确认
        """
        intent_type = intent_result.intent_type
        params = intent_result.execution_params
        
        validation_result, sanitized_data = self._secure_gateway.validate_parameters(
            intent_type, params
        )
        
        if not validation_result.is_valid:
            error_messages = "\n  - ".join([str(e) for e in validation_result.errors])
            return NLIResponse(
                response_type=ResponseType.ERROR,
                content=f"参数校验失败：\n  - {error_messages}",
                intent_result=intent_result,
                validation_result=validation_result
            )
        
        plan = self._secure_gateway.create_action_plan(
            intent_type=intent_type,
            params=params,
            sanitized_data=sanitized_data,
            validation_result=validation_result
        )
        
        request = self._secure_gateway.create_confirmation_request(
            plan=plan,
            confirm_callback=None,
            reject_callback=None
        )
        
        self._pending_confirmation = request
        
        is_critical = intent_type in self.CRITICAL_INTENTS
        warning_text = "⚠️ 【警告】这是一个高风险操作，请仔细确认！\n\n" if is_critical else ""
        
        content = f"""{warning_text}📋 检测到写操作，需要您确认后才能执行。

{plan.to_markdown()}

请输入 '确认' 执行此操作，或输入 '取消' 放弃。"""
        
        return NLIResponse(
            response_type=ResponseType.CONFIRMATION_REQUIRED,
            content=content,
            intent_result=intent_result,
            action_plan=plan,
            confirmation_request=request,
            validation_result=validation_result
        )
    
    def _execute_read_operation(self,
                                  intent_type: IntentType,
                                  params: Dict[str, Any],
                                  use_llm: bool) -> NLIResponse:
        """执行读操作"""
        
        handlers = {
            IntentType.QUERY_STUDENT: self._handle_query_student,
            IntentType.QUERY_STATISTICS: self._handle_query_statistics,
            IntentType.QUERY_FAILING: self._handle_query_failing,
            IntentType.QUERY_SCORE_RANK: self._handle_query_rank,
            IntentType.GET_DIAGNOSIS: self._handle_get_diagnosis,
            IntentType.GET_ADVICE: self._handle_get_diagnosis,
            IntentType.QUERY_ATTENDANCE: self._handle_query_attendance,
            IntentType.VIEW_AUDIT_LOG: self._handle_audit_log,
            IntentType.VIEW_RECYCLE_BIN: self._handle_recycle_bin,
            IntentType.SHOW_MENU: self._handle_show_menu,
            IntentType.HELP: self._handle_help,
        }
        
        handler = handlers.get(intent_type)
        
        if handler:
            return handler(params, use_llm)
        
        return NLIResponse(
            response_type=ResponseType.ERROR,
            content=f"未找到读操作处理器: {intent_type.value}"
        )
    
    def _execute_write_operation(self,
                                   intent_type: IntentType,
                                   params: Dict[str, Any]) -> NLIResponse:
        """执行写操作（确认后调用）"""
        
        if intent_type == IntentType.ADD_STUDENT:
            try:
                student = self._service.add_student(
                    student_id=params["student_id"],
                    name=params["name"],
                    age=params.get("age"),
                    score=params.get("score")
                )
                
                content = f"✅ 添加成功！\n{self._formatter.format_student_info(student)}"
                
                return NLIResponse(
                    response_type=ResponseType.ACTION,
                    content=content,
                    action_params={"student_id": params["student_id"]}
                )
            except Exception as e:
                return NLIResponse(
                    response_type=ResponseType.ERROR,
                    content=f"添加失败: {str(e)}"
                )
        
        elif intent_type == IntentType.DELETE_STUDENT:
            try:
                student_id = params["student_id"]
                self._service.delete_student(student_id)
                
                return NLIResponse(
                    response_type=ResponseType.ACTION,
                    content=f"✅ 已将学生 {student_id} 移至回收站。",
                    action_params={"student_id": student_id}
                )
            except Exception as e:
                return NLIResponse(
                    response_type=ResponseType.ERROR,
                    content=f"删除失败: {str(e)}"
                )
        
        elif intent_type == IntentType.UPDATE_STUDENT:
            try:
                student_id = params["student_id"]
                updates = {}
                if "name" in params:
                    updates["name"] = params["name"]
                if "age" in params:
                    updates["age"] = params["age"]
                if "score" in params:
                    updates["score"] = params["score"]
                
                student = self._service.update_student(
                    student_id=student_id,
                    **updates
                )
                
                content = f"✅ 修改成功！\n{self._formatter.format_student_info(student)}"
                
                return NLIResponse(
                    response_type=ResponseType.ACTION,
                    content=content,
                    action_params={"student_id": student_id, "updates": updates}
                )
            except Exception as e:
                return NLIResponse(
                    response_type=ResponseType.ERROR,
                    content=f"修改失败: {str(e)}"
                )
        
        return NLIResponse(
            response_type=ResponseType.ERROR,
            content=f"未找到写操作处理器: {intent_type.value}"
        )
    
    def _handle_query_student(self, params: Dict[str, Any], use_llm: bool) -> NLIResponse:
        """处理查询学生"""
        student_id = params.get("student_id")
        student_name = params.get("student_name")
        
        if student_id:
            student = self._service.get_student(student_id)
            if student:
                content = self._formatter.format_student_info(student)
                return NLIResponse(
                    response_type=ResponseType.ACTION,
                    content=content,
                    action_params={"student_id": student_id}
                )
            else:
                return NLIResponse(
                    response_type=ResponseType.ERROR,
                    content=f"未找到学号为 {student_id} 的学生",
                    follow_up_questions=["您想尝试用姓名查询吗？"]
                )
        
        elif student_name:
            students = self._service.search_by_name(student_name)
            if students:
                if len(students) == 1:
                    content = self._formatter.format_student_info(students[0])
                    return NLIResponse(
                        response_type=ResponseType.ACTION,
                        content=content,
                        action_params={"student_name": student_name}
                    )
                else:
                    lines = [f"找到 {len(students)} 位同名学生："]
                    for s in students:
                        lines.append(f"- {s.student_id}: {s.name}")
                    return NLIResponse(
                        response_type=ResponseType.TEXT,
                        content="\n".join(lines),
                        follow_up_questions=["请指定学号进行查询"]
                    )
            else:
                return NLIResponse(
                    response_type=ResponseType.ERROR,
                    content=f"未找到姓名为 {student_name} 的学生"
                )
        
        else:
            return NLIResponse(
                response_type=ResponseType.QUESTION,
                content="您想查询哪位学生？请提供学号或姓名。",
                follow_up_questions=["需要我显示所有学生列表吗？"]
            )
    
    def _handle_query_statistics(self, params: Dict[str, Any], use_llm: bool) -> NLIResponse:
        """处理查询统计"""
        stats = self._service.get_statistics()
        
        content = self._formatter.format_statistics(stats)
        
        return NLIResponse(
            response_type=ResponseType.ACTION,
            content=content
        )
    
    def _handle_query_failing(self, params: Dict[str, Any], use_llm: bool) -> NLIResponse:
        """处理查询不及格学生"""
        threshold = params.get("threshold", 60)
        
        students = self._service.get_all_students()
        failing = [s for s in students if s.score is not None and s.score < threshold]
        
        content = self._formatter.format_failing_students(failing, threshold)
        
        return NLIResponse(
            response_type=ResponseType.ACTION,
            content=content,
            action_params={"threshold": threshold, "count": len(failing)}
        )
    
    def _handle_query_rank(self, params: Dict[str, Any], use_llm: bool) -> NLIResponse:
        """处理查询排名"""
        top_n = params.get("top_n", 10)
        descending = params.get("descending", True)
        
        students = self._service.get_all_students()
        sorted_students = sorted(
            students,
            key=lambda s: s.score or 0,
            reverse=descending
        )
        
        top_students = sorted_students[:top_n]
        
        content = self._formatter.format_rankings(top_students, top_n, descending)
        
        return NLIResponse(
            response_type=ResponseType.ACTION,
            content=content,
            action_params={"top_n": top_n}
        )
    
    def _handle_get_diagnosis(self, params: Dict[str, Any], use_llm: bool) -> NLIResponse:
        """处理获取学习诊断"""
        from .tutor import AITutor, DiagnosisCategory
        
        student_id = params.get("student_id")
        
        tutor = AITutor(self._service, self._llm)
        
        if student_id:
            try:
                diagnosis = tutor.generate_diagnosis(
                    student_id=student_id,
                    category=DiagnosisCategory.COMPREHENSIVE,
                    use_llm=use_llm
                )
                
                content = self._formatter.format_diagnosis(diagnosis)
                
                return NLIResponse(
                    response_type=ResponseType.ACTION,
                    content=content,
                    action_params={"student_id": student_id}
                )
            except Exception as e:
                return NLIResponse(
                    response_type=ResponseType.ERROR,
                    content=f"生成诊断报告失败: {str(e)}"
                )
        
        try:
            report = tutor.get_class_report(use_llm=use_llm)
            return NLIResponse(
                response_type=ResponseType.ACTION,
                content=report
            )
        except Exception as e:
            return NLIResponse(
                response_type=ResponseType.ERROR,
                content=f"生成班级报告失败: {str(e)}"
            )
    
    def _handle_query_attendance(self, params: Dict[str, Any], use_llm: bool) -> NLIResponse:
        """处理查询考勤"""
        if not self._iot:
            return NLIResponse(
                response_type=ResponseType.TEXT,
                content="📋 考勤功能\n\nIoT 系统未初始化。请先配置物联网设备接口。"
            )
        
        student_id = params.get("student_id")
        
        if student_id:
            report = self._iot.generate_attendance_report(student_id)
            content = self._formatter.format_attendance_report(report)
            
            return NLIResponse(
                response_type=ResponseType.ACTION,
                content=content,
                action_params={"student_id": student_id}
            )
        
        summary = self._iot.get_attendance_summary()
        locations = self._iot.get_all_current_locations()
        
        lines = [
            "📋 考勤汇总",
            "=" * 40,
            f"总记录数: {summary['total_records']}",
            f"打卡次数: {summary['check_in_count']}",
            f"当前在线人数: {len(locations)}",
        ]
        
        if locations:
            lines.append("\n📍 当前位置分布:")
            location_count: Dict[str, int] = {}
            for loc in locations:
                location_count[loc.location_name] = location_count.get(loc.location_name, 0) + 1
            
            for loc_name, count in location_count.items():
                lines.append(f"- {loc_name}: {count} 人")
        
        return NLIResponse(
            response_type=ResponseType.ACTION,
            content="\n".join(lines)
        )
    
    def _handle_audit_log(self, params: Dict[str, Any], use_llm: bool) -> NLIResponse:
        """处理查看审计日志"""
        logs = self._service.get_audit_logs(limit=20)
        
        if not logs:
            return NLIResponse(
                response_type=ResponseType.TEXT,
                content="暂无审计日志记录。"
            )
        
        lines = ["📋 操作审计日志（最近20条）", "=" * 60]
        
        for log in logs:
            lines.append(f"[{log.timestamp.strftime('%H:%M:%S')}] {log.action}: {log.description}")
        
        return NLIResponse(
            response_type=ResponseType.ACTION,
            content="\n".join(lines)
        )
    
    def _handle_recycle_bin(self, params: Dict[str, Any], use_llm: bool) -> NLIResponse:
        """处理查看回收站"""
        stats = self._service.get_recycle_bin_stats()
        
        if stats.total_count == 0:
            return NLIResponse(
                response_type=ResponseType.TEXT,
                content="🗑️ 回收站为空。"
            )
        
        lines = [
            "🗑️ 回收站",
            "=" * 40,
            f"已删除学生数: {stats.total_count}",
            f"最早删除: {stats.earliest_deleted.strftime('%Y-%m-%d %H:%M') if stats.earliest_deleted else '无'}",
            f"最近删除: {stats.latest_deleted.strftime('%Y-%m-%d %H:%M') if stats.latest_deleted else '无'}",
        ]
        
        lines.append("\n请在菜单中使用完整的回收站功能。")
        
        return NLIResponse(
            response_type=ResponseType.ACTION,
            content="\n".join(lines)
        )
    
    def _handle_show_menu(self, params: Dict[str, Any], use_llm: bool) -> NLIResponse:
        """处理显示菜单"""
        return NLIResponse(
            response_type=ResponseType.TEXT,
            content="""📋 学生管理系统 - 菜单

【学生管理】
1. 添加学生
2. 删除学生
3. 修改学生信息
4. 查询学生信息
5. 列出所有学生
6. 批量导入学生
7. 批量导出学生

【查询分析】
8. 查询成绩统计
9. 查看不及格学生
10. 成绩排名
11. 生成学习诊断报告

【系统功能】
12. 查看回收站
13. 清空回收站
14. 恢复学生
15. 查看审计日志
16. 切换存储方式
17. 用户登录

【AI 功能】
- 直接用自然语言提问，如：
  "帮我查不及格的学生"
  "给张三生成学习诊断"

⚠️ 注意：写操作（添加、修改、删除）需要确认后才会执行

0. 退出系统

请选择功能编号或直接用自然语言描述需求。"""
        )
    
    def _handle_help(self, params: Dict[str, Any], use_llm: bool) -> NLIResponse:
        """处理帮助"""
        return NLIResponse(
            response_type=ResponseType.TEXT,
            content="""🤖 AI 辅导员使用指南

【安全架构说明】
本系统实现了 AI 辅助模式与强一致性核心分离：

1. 🔍 读操作（安全）
   - 查询学生信息
   - 查看成绩统计
   - 生成学习诊断
   - 查询考勤数据
   这些操作直接执行，结果会通过 AI 润色

2. ✏️ 写操作（需确认）
   - 添加学生
   - 修改学生信息
   - 删除学生（高风险）
   这些操作会：
   a. 先进行强类型参数校验
   b. 生成操作摘要（Action Plan）
   c. 强制要求用户确认
   d. 确认后才会执行

【自然语言交互示例】
- "帮我查一下学号 S001 的信息"
- "看看有哪些学生不及格"
- "统计一下班级平均分"
- "添加学生，学号 S100，姓名王五"
- "删除学号 S001"

【快捷指令】
- "菜单" 或 "帮助"：显示帮助信息
- "统计"：显示成绩统计
- "不及格"：查看不及格学生
- "诊断"：生成学习诊断报告"""
        )
    
    def _get_system_prompt(self) -> str:
        """获取系统提示"""
        return """你是一位校园 AI 辅导员，帮助师生管理学生信息和查询数据。

你可以：
1. 查询学生信息（学号、姓名、成绩等）
2. 提供成绩统计（平均分、排名、及格率等）
3. 分析学习情况并提供建议
4. 查询考勤数据

安全规则：
- 对于涉及修改数据的操作（添加、修改、删除），你应该告知用户需要确认后才能执行
- 读操作可以直接响应

请用友好、专业的中文回答用户的问题。如果不确定，建议用户使用菜单功能。"""


NaturalLanguageInterface = SecureNaturalLanguageInterface


class SecureTextInterface:
    """
    安全文本交互界面
    
    支持确认流程的交互
    """
    
    def __init__(self, nli: SecureNaturalLanguageInterface):
        self._nli = nli
        self._running = False
    
    def start(self):
        """启动交互"""
        self._running = True
        
        print("\n" + "=" * 60)
        print("🤖 AI 辅导员 - 安全自然语言交互模式")
        print("=" * 60)
        print("⚠️ 安全架构已启用：")
        print("   - 读操作：直接执行，结果 AI 润色")
        print("   - 写操作：参数校验 → 生成摘要 → 需确认执行")
        print("")
        print("您可以直接用中文提问，例如：")
        print("- '帮我查不及格的学生'")
        print("- '统计班级成绩'")
        print("- '添加学生，学号S001，姓名张三'")
        print("\n输入 'quit' 或 'exit' 退出交互模式")
        print("-" * 60)
        
        while self._running:
            try:
                prompt = "💬 您说: "
                if self._nli.has_pending_confirmation:
                    prompt = "🔒 请确认 (确认/取消): "
                
                user_input = input(f"\n{prompt}").strip()
                
                if not user_input:
                    continue
                
                if user_input.lower() in ["quit", "exit", "退出", "q"]:
                    self._running = False
                    print("👋 退出自然语言交互模式")
                    break
                
                response = self._nli.process(user_input)
                
                print(f"\n🤖 AI辅导员:")
                print(response.content)
                
                if response.response_type == ResponseType.CONFIRMATION_REQUIRED:
                    print("\n💡 提示：请输入 '确认' 执行操作，或输入 '取消' 放弃")
                
                if response.follow_up_questions:
                    print(f"\n💡 您可能还想问：")
                    for q in response.follow_up_questions:
                        print(f"  • {q}")
            
            except KeyboardInterrupt:
                self._running = False
                print("\n👋 已退出交互模式")
                break
            except Exception as e:
                print(f"\n❌ 发生错误: {e}")
    
    def stop(self):
        """停止交互"""
        self._running = False


TextInterface = SecureTextInterface
