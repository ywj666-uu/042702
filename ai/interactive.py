from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Callable, Union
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


class NaturalLanguageInterface:
    """
    自然语言交互接口
    
    整合 NLU、LLM、Service 层，提供自然语言交互能力
    """
    
    def __init__(self,
                 student_service: Optional[StudentService] = None,
                 iot_system: Optional[SmartCardSystem] = None,
                 llm_backend: Optional[LLMBackend] = None,
                 nlu_engine: Optional[NLUEngine] = None,
                 conversation_manager: Optional[ConversationManager] = None):
        
        self._service = student_service or StudentService()
        self._iot = iot_system
        self._llm = llm_backend or MockLLMBackend()
        self._nlu = nlu_engine or SimpleNLUEngine()
        self._conv_manager = conversation_manager or ConversationManager()
        
        self._action_handlers: Dict[IntentType, Callable] = {}
        self._setup_action_handlers()
    
    def _setup_action_handlers(self):
        """设置动作处理器"""
        self._action_handlers = {
            IntentType.QUERY_STUDENT: self._handle_query_student,
            IntentType.QUERY_STATISTICS: self._handle_query_statistics,
            IntentType.QUERY_FAILING: self._handle_query_failing,
            IntentType.QUERY_SCORE_RANK: self._handle_query_rank,
            IntentType.ADD_STUDENT: self._handle_add_student,
            IntentType.DELETE_STUDENT: self._handle_delete_student,
            IntentType.UPDATE_STUDENT: self._handle_update_student,
            IntentType.IMPORT_DATA: self._handle_import,
            IntentType.EXPORT_DATA: self._handle_export,
            IntentType.VIEW_AUDIT_LOG: self._handle_audit_log,
            IntentType.VIEW_RECYCLE_BIN: self._handle_recycle_bin,
            IntentType.QUERY_ATTENDANCE: self._handle_query_attendance,
            IntentType.GET_DIAGNOSIS: self._handle_get_diagnosis,
            IntentType.GET_ADVICE: self._handle_get_advice,
            IntentType.SHOW_MENU: self._handle_show_menu,
            IntentType.HELP: self._handle_help,
        }
    
    def process(self, 
                user_input: str,
                conversation_id: str = "default",
                use_llm: bool = True) -> NLIResponse:
        """
        处理用户输入
        
        Args:
            user_input: 用户自然语言输入
            conversation_id: 对话ID
            use_llm: 是否使用 LLM
            
        Returns:
            NLIResponse: 处理结果
        """
        self._conv_manager.add_user_message(conversation_id, user_input)
        
        intent_result = self._nlu.parse(user_input)
        
        handler = self._action_handlers.get(intent_result.intent_type)
        
        if handler:
            try:
                response = handler(intent_result)
                response.intent_result = intent_result
                
                self._conv_manager.add_assistant_message(
                    conversation_id,
                    response.content,
                    {"intent": intent_result.intent_type.value}
                )
                
                return response
            except Exception as e:
                return NLIResponse(
                    response_type=ResponseType.ERROR,
                    content=f"处理请求时出错: {str(e)}",
                    intent_result=intent_result
                )
        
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
    
    def _get_system_prompt(self) -> str:
        """获取系统提示"""
        return """你是一位校园 AI 辅导员，帮助师生管理学生信息和查询数据。
你可以：
1. 查询学生信息（学号、姓名、成绩等）
2. 提供成绩统计（平均分、排名、及格率等）
3. 分析学习情况并提供建议
4. 查询考勤数据

请用友好、专业的中文回答用户的问题。如果不确定，建议用户使用菜单功能。"""
    
    def _handle_query_student(self, intent: IntentResult) -> NLIResponse:
        """处理查询学生"""
        params = intent.execution_params
        
        student_id = params.get("student_id")
        student_name = params.get("student_name")
        
        if student_id:
            student = self._service.get_student(student_id)
            if student:
                return NLIResponse(
                    response_type=ResponseType.ACTION,
                    content=self._format_student_info(student),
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
                    return NLIResponse(
                        response_type=ResponseType.ACTION,
                        content=self._format_student_info(students[0]),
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
    
    def _handle_query_statistics(self, intent: IntentResult) -> NLIResponse:
        """处理查询统计"""
        stats = self._service.get_statistics()
        
        lines = [
            "📊 班级成绩统计",
            "=" * 40,
            f"👥 学生总数: {stats.total_students} 人",
            f"📈 平均分: {stats.average_score:.1f} 分",
            f"🏆 最高分: {stats.max_score:.1f} 分",
            f"📉 最低分: {stats.min_score:.1f} 分",
            f"✅ 及格人数: {stats.pass_count} 人",
            f"📊 及格率: {stats.pass_rate:.1f}%",
        ]
        
        return NLIResponse(
            response_type=ResponseType.ACTION,
            content="\n".join(lines)
        )
    
    def _handle_query_failing(self, intent: IntentResult) -> NLIResponse:
        """处理查询不及格学生"""
        threshold = intent.execution_params.get("threshold", 60)
        
        students = self._service.get_all_students()
        failing = [s for s in students if s.score is not None and s.score < threshold]
        
        if not failing:
            return NLIResponse(
                response_type=ResponseType.TEXT,
                content=f"🎉 恭喜！没有学生成绩低于 {threshold} 分。"
            )
        
        lines = [
            f"⚠️ 成绩低于 {threshold} 分的学生 ({len(failing)} 人)",
            "=" * 50,
        ]
        
        for s in failing:
            lines.append(f"• {s.student_id} - {s.name}: {s.score:.1f} 分")
        
        lines.append("")
        lines.append("💡 建议与这些学生沟通，了解学习困难并提供帮助。")
        
        return NLIResponse(
            response_type=ResponseType.ACTION,
            content="\n".join(lines),
            action_params={"threshold": threshold, "count": len(failing)}
        )
    
    def _handle_query_rank(self, intent: IntentResult) -> NLIResponse:
        """处理查询排名"""
        top_n = intent.execution_params.get("top_n", 10)
        descending = intent.execution_params.get("descending", True)
        
        students = self._service.get_all_students()
        sorted_students = sorted(
            students,
            key=lambda s: s.score or 0,
            reverse=descending
        )
        
        top_students = sorted_students[:top_n]
        
        order = "前" if descending else "后"
        lines = [
            f"🏆 成绩排名 {order}{len(top_students)} 名",
            "=" * 50,
        ]
        
        for i, s in enumerate(top_students, 1):
            score_str = f"{s.score:.1f} 分" if s.score else "暂无成绩"
            lines.append(f"{i}. {s.student_id} - {s.name}: {score_str}")
        
        return NLIResponse(
            response_type=ResponseType.ACTION,
            content="\n".join(lines),
            action_params={"top_n": top_n}
        )
    
    def _handle_add_student(self, intent: IntentResult) -> NLIResponse:
        """处理添加学生"""
        params = intent.execution_params
        
        required = ["student_id", "name"]
        missing = [k for k in required if k not in params]
        
        if missing:
            return NLIResponse(
                response_type=ResponseType.QUESTION,
                content=f"添加学生需要以下信息：\n- 学号\n- 姓名\n\n请补充缺失的信息。",
                follow_up_questions=["您想提供学号吗？", "您想提供姓名吗？"]
            )
        
        try:
            student = self._service.add_student(
                student_id=params["student_id"],
                name=params["name"],
                age=params.get("age"),
                score=params.get("score")
            )
            
            return NLIResponse(
                response_type=ResponseType.ACTION,
                content=f"✅ 添加成功！\n{self._format_student_info(student)}",
                action_params={"student_id": params["student_id"]}
            )
        except Exception as e:
            return NLIResponse(
                response_type=ResponseType.ERROR,
                content=f"添加失败: {str(e)}"
            )
    
    def _handle_delete_student(self, intent: IntentResult) -> NLIResponse:
        """处理删除学生"""
        params = intent.execution_params
        student_id = params.get("student_id")
        
        if not student_id:
            return NLIResponse(
                response_type=ResponseType.QUESTION,
                content="删除学生需要提供学号。您想删除哪位学生？"
            )
        
        try:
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
    
    def _handle_update_student(self, intent: IntentResult) -> NLIResponse:
        """处理更新学生"""
        params = intent.execution_params
        student_id = params.get("student_id")
        
        if not student_id:
            return NLIResponse(
                response_type=ResponseType.QUESTION,
                content="修改学生信息需要提供学号。您想修改哪位学生的信息？"
            )
        
        updates = {}
        if "name" in params:
            updates["name"] = params["name"]
        if "age" in params:
            updates["age"] = params["age"]
        if "score" in params:
            updates["score"] = params["score"]
        
        if not updates:
            return NLIResponse(
                response_type=ResponseType.QUESTION,
                content="请提供需要修改的信息（姓名、年龄或成绩）。"
            )
        
        try:
            student = self._service.update_student(
                student_id=student_id,
                **updates
            )
            
            return NLIResponse(
                response_type=ResponseType.ACTION,
                content=f"✅ 修改成功！\n{self._format_student_info(student)}",
                action_params={"student_id": student_id, "updates": updates}
            )
        except Exception as e:
            return NLIResponse(
                response_type=ResponseType.ERROR,
                content=f"修改失败: {str(e)}"
            )
    
    def _handle_import(self, intent: IntentResult) -> NLIResponse:
        """处理导入数据"""
        return NLIResponse(
            response_type=ResponseType.TEXT,
            content="📁 批量导入功能\n\n请在菜单中选择导入功能，然后提供文件路径。\n\n支持的格式：CSV、JSON"
        )
    
    def _handle_export(self, intent: IntentResult) -> NLIResponse:
        """处理导出数据"""
        return NLIResponse(
            response_type=ResponseType.TEXT,
            content="📤 数据导出功能\n\n请在菜单中选择导出功能。\n\n支持的格式：CSV、JSON\n数据将保存到 backup 目录。"
        )
    
    def _handle_audit_log(self, intent: IntentResult) -> NLIResponse:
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
    
    def _handle_recycle_bin(self, intent: IntentResult) -> NLIResponse:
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
    
    def _handle_query_attendance(self, intent: IntentResult) -> NLIResponse:
        """处理查询考勤"""
        if not self._iot:
            return NLIResponse(
                response_type=ResponseType.TEXT,
                content="📋 考勤功能\n\nIoT 系统未初始化。请先配置物联网设备接口。"
            )
        
        params = intent.execution_params
        student_id = params.get("student_id")
        
        if student_id:
            report = self._iot.generate_attendance_report(student_id)
            return NLIResponse(
                response_type=ResponseType.ACTION,
                content=report,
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
    
    def _handle_get_diagnosis(self, intent: IntentResult) -> NLIResponse:
        """处理获取学习诊断"""
        from .tutor import AITutor, DiagnosisCategory
        
        params = intent.execution_params
        student_id = params.get("student_id")
        
        tutor = AITutor(self._service, self._llm)
        
        if student_id:
            try:
                diagnosis = tutor.generate_diagnosis(
                    student_id=student_id,
                    category=DiagnosisCategory.COMPREHENSIVE,
                    use_llm=True
                )
                
                return NLIResponse(
                    response_type=ResponseType.ACTION,
                    content=diagnosis.to_markdown(),
                    action_params={"student_id": student_id}
                )
            except Exception as e:
                return NLIResponse(
                    response_type=ResponseType.ERROR,
                    content=f"生成诊断报告失败: {str(e)}"
                )
        
        try:
            report = tutor.get_class_report(use_llm=True)
            return NLIResponse(
                response_type=ResponseType.ACTION,
                content=report
            )
        except Exception as e:
            return NLIResponse(
                response_type=ResponseType.ERROR,
                content=f"生成班级报告失败: {str(e)}"
            )
    
    def _handle_get_advice(self, intent: IntentResult) -> NLIResponse:
        """处理获取学习建议"""
        return self._handle_get_diagnosis(intent)
    
    def _handle_show_menu(self, intent: IntentResult) -> NLIResponse:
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
  "添加学生，学号S001，姓名李四"

0. 退出系统

请选择功能编号或直接用自然语言描述需求。"""
        )
    
    def _handle_help(self, intent: IntentResult) -> NLIResponse:
        """处理帮助"""
        return NLIResponse(
            response_type=ResponseType.TEXT,
            content="""🤖 AI 辅导员使用指南

【自然语言交互】
您可以直接用中文提问，例如：
- "帮我查一下学号 S001 的信息"
- "看看有哪些学生不及格"
- "统计一下班级平均分"
- "给张三生成学习诊断报告"
- "添加学生，学号 S100，姓名王五，年龄 17，成绩 85"

【快捷指令】
- "菜单" 或 "帮助"：显示帮助信息
- "统计"：显示成绩统计
- "不及格"：查看不及格学生
- "诊断"：生成学习诊断报告

【权限说明】
某些功能需要管理员权限。如果遇到权限不足提示，请先使用管理员账户登录。"""
        )
    
    def _format_student_info(self, student: StudentDTO) -> str:
        """格式化学生信息"""
        lines = [
            f"📋 学生信息",
            "-" * 30,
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
        
        return "\n".join(lines)


class TextInterface:
    """
    文本交互界面
    
    简单的命令行文本交互
    """
    
    def __init__(self, nli: NaturalLanguageInterface):
        self._nli = nli
        self._running = False
    
    def start(self):
        """启动交互"""
        self._running = True
        
        print("\n" + "=" * 60)
        print("🤖 AI 辅导员 - 自然语言交互模式")
        print("=" * 60)
        print("您可以直接用中文提问，例如：")
        print("- '帮我查不及格的学生'")
        print("- '统计班级成绩'")
        print("- '显示菜单'")
        print("\n输入 'quit' 或 'exit' 退出交互模式")
        print("-" * 60)
        
        while self._running:
            try:
                user_input = input("\n💬 您说: ").strip()
                
                if not user_input:
                    continue
                
                if user_input.lower() in ["quit", "exit", "退出", "q"]:
                    self._running = False
                    print("👋 退出自然语言交互模式")
                    break
                
                response = self._nli.process(user_input)
                
                print(f"\n🤖 AI辅导员:")
                print(response.content)
                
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
