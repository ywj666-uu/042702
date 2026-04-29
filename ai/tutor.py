from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Callable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import json

from .llm import LLMBackend, MockLLMBackend, ChatMessage
from models import Student
from services import StudentService, StudentDTO, StatisticsDTO


class DiagnosisCategory(Enum):
    """诊断类别"""
    ACADEMIC = "academic"
    BEHAVIORAL = "behavioral"
    ATTENDANCE = "attendance"
    COMPREHENSIVE = "comprehensive"


class AdvicePriority(Enum):
    """建议优先级"""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class PersonalizedAdvice:
    """个性化学习建议"""
    advice_id: str
    category: DiagnosisCategory
    priority: AdvicePriority
    title: str
    content: str
    actionable_steps: List[str] = field(default_factory=list)
    expected_outcome: str = ""
    target_student_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    
    def to_markdown(self) -> str:
        priority_icons = {
            AdvicePriority.CRITICAL: "🔴",
            AdvicePriority.HIGH: "🟠",
            AdvicePriority.MEDIUM: "🟡",
            AdvicePriority.LOW: "🟢",
        }
        
        lines = [
            f"{priority_icons.get(self.priority, '⚪')} **{self.title}**",
            f"",
            f"{self.content}",
            f"",
        ]
        
        if self.actionable_steps:
            lines.append("**可执行步骤：**")
            for i, step in enumerate(self.actionable_steps, 1):
                lines.append(f"{i}. {step}")
            lines.append("")
        
        if self.expected_outcome:
            lines.append(f"**预期效果：** {self.expected_outcome}")
        
        return "\n".join(lines)


@dataclass
class LearningDiagnosis:
    """学习诊断报告"""
    diagnosis_id: str
    student_id: str
    student_name: str
    category: DiagnosisCategory
    created_at: datetime = field(default_factory=datetime.now)
    
    strengths: List[str] = field(default_factory=list)
    weaknesses: List[str] = field(default_factory=list)
    
    current_score: Optional[float] = None
    class_average: Optional[float] = None
    score_rank: Optional[int] = None
    total_students: Optional[int] = None
    
    attendance_rate: Optional[float] = None
    late_count: Optional[int] = None
    absent_count: Optional[int] = None
    
    advices: List[PersonalizedAdvice] = field(default_factory=list)
    summary: str = ""
    raw_llm_response: Optional[str] = None
    
    def to_markdown(self) -> str:
        lines = [
            f"# 📊 学习诊断报告",
            f"",
            f"## 基本信息",
            f"- **学号：** {self.student_id}",
            f"- **姓名：** {self.student_name}",
            f"- **诊断类别：** {self._category_name()}",
            f"- **生成时间：** {self.created_at.strftime('%Y-%m-%d %H:%M:%S')}",
            f"",
        ]
        
        if self.current_score is not None or self.class_average is not None:
            lines.append("## 学业表现")
            if self.current_score is not None:
                lines.append(f"- **当前成绩：** {self.current_score:.1f} 分")
            if self.class_average is not None:
                lines.append(f"- **班级平均：** {self.class_average:.1f} 分")
            if self.score_rank is not None and self.total_students:
                lines.append(f"- **班级排名：** 第 {self.score_rank} 名 / 共 {self.total_students} 人")
            lines.append("")
        
        if self.attendance_rate is not None:
            lines.append("## 考勤情况")
            lines.append(f"- **出勤率：** {self.attendance_rate:.1f}%")
            if self.absent_count is not None:
                lines.append(f"- **旷课次数：** {self.absent_count} 次")
            if self.late_count is not None:
                lines.append(f"- **迟到次数：** {self.late_count} 次")
            lines.append("")
        
        lines.append("## 优势与不足")
        lines.append("")
        lines.append("### ✅ 优势")
        if self.strengths:
            for s in self.strengths:
                lines.append(f"- {s}")
        else:
            lines.append("- 暂无显著优势分析")
        lines.append("")
        
        lines.append("### ⚠️ 不足")
        if self.weaknesses:
            for w in self.weaknesses:
                lines.append(f"- {w}")
        else:
            lines.append("- 表现良好，无明显不足")
        lines.append("")
        
        if self.summary:
            lines.append("## 📝 诊断摘要")
            lines.append(self.summary)
            lines.append("")
        
        if self.advices:
            lines.append("## 💡 个性化建议")
            lines.append("")
            for advice in self.advices:
                lines.append(advice.to_markdown())
                lines.append("")
        
        return "\n".join(lines)
    
    def _category_name(self) -> str:
        category_names = {
            DiagnosisCategory.ACADEMIC: "学业诊断",
            DiagnosisCategory.BEHAVIORAL: "行为诊断",
            DiagnosisCategory.ATTENDANCE: "考勤诊断",
            DiagnosisCategory.COMPREHENSIVE: "综合诊断",
        }
        return category_names.get(self.category, "未知")


@dataclass
class TutorConfig:
    """AI辅导员配置"""
    enable_llm: bool = True
    mock_mode: bool = True
    diagnosis_template: str = """
你是一位专业的教育辅导员。请根据以下学生信息生成学习诊断报告：

学生信息：
- 学号：{student_id}
- 姓名：{student_name}
- 当前成绩：{current_score} 分
- 班级平均：{class_average} 分
- 班级排名：第 {score_rank} 名

请按以下 JSON 格式输出诊断报告：
{{
    "strengths": ["优势1", "优势2"],
    "weaknesses": ["不足1", "不足2"],
    "summary": "简短的诊断摘要",
    "advices": [
        {{
            "category": "academic",
            "priority": "high",
            "title": "建议标题",
            "content": "建议内容",
            "actionable_steps": ["步骤1", "步骤2"],
            "expected_outcome": "预期效果"
        }}
    ]
}}
"""
    advice_template: str = """
你是一位专业的教育顾问。请根据学生的具体情况提供个性化的学习建议。

学生情况：
{student_context}

请按 JSON 格式输出建议，格式同上。
"""


class AITutor:
    """
    AI 辅导员
    
    负责：
    1. 基于学生数据生成学习诊断报告
    2. 提供个性化学习建议
    3. 与 LLM 后端集成
    """
    
    def __init__(self,
                 student_service: Optional[StudentService] = None,
                 llm_backend: Optional[LLMBackend] = None,
                 config: Optional[TutorConfig] = None):
        self._student_service = student_service or StudentService()
        self._llm_backend = llm_backend or MockLLMBackend()
        self._config = config or TutorConfig()
        
        self._diagnosis_count = 0
    
    @property
    def llm_backend(self) -> LLMBackend:
        return self._llm_backend
    
    @llm_backend.setter
    def llm_backend(self, backend: LLMBackend):
        self._llm_backend = backend
    
    def generate_diagnosis(self,
                            student_id: str,
                            category: DiagnosisCategory = DiagnosisCategory.COMPREHENSIVE,
                            use_llm: bool = True) -> LearningDiagnosis:
        """
        生成学生学习诊断报告
        
        Args:
            student_id: 学生学号
            category: 诊断类别
            use_llm: 是否使用 LLM 增强诊断
            
        Returns:
            LearningDiagnosis: 学习诊断报告
        """
        student = self._student_service.get_student(student_id)
        if not student:
            raise ValueError(f"学生不存在: {student_id}")
        
        dto = StudentDTO.from_student(student)
        stats = self._student_service.get_statistics()
        
        score_rank = self._calculate_rank(dto.score, stats)
        
        diagnosis = LearningDiagnosis(
            diagnosis_id=f"DGN-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            student_id=dto.student_id,
            student_name=dto.name,
            category=category,
            current_score=dto.score,
            class_average=stats.average_score,
            score_rank=score_rank,
            total_students=stats.total_students,
        )
        
        self._generate_basic_analysis(diagnosis, dto, stats)
        
        if use_llm and self._config.enable_llm:
            self._enhance_with_llm(diagnosis, dto, stats)
        
        self._diagnosis_count += 1
        
        return diagnosis
    
    def _calculate_rank(self, score: float, stats: StatisticsDTO) -> Optional[int]:
        """计算排名"""
        if not stats or score is None:
            return None
        
        students = self._student_service.list_all_students()
        sorted_students = sorted(students, key=lambda s: s.score or 0, reverse=True)
        
        for i, s in enumerate(sorted_students, 1):
            if s.student_id == students[0].student_id if students else None:
                if s.score == score:
                    return i
        
        return None
    
    def _generate_basic_analysis(self,
                                   diagnosis: LearningDiagnosis,
                                   dto: StudentDTO,
                                   stats: StatisticsDTO):
        """
        生成基础分析（不依赖 LLM）
        """
        strengths = []
        weaknesses = []
        
        if dto.score is not None and stats.average_score is not None:
            if dto.score > stats.average_score:
                diff = dto.score - stats.average_score
                strengths.append(f"成绩高于班级平均 {diff:.1f} 分，学习表现优秀")
            elif dto.score < stats.average_score:
                diff = stats.average_score - dto.score
                weaknesses.append(f"成绩低于班级平均 {diff:.1f} 分，需要加强学习")
        
        if dto.score is not None:
            if dto.score >= 90:
                strengths.append("成绩优秀，基础知识掌握牢固")
            elif dto.score >= 80:
                strengths.append("成绩良好，继续保持可以更优秀")
            elif dto.score >= 60:
                weaknesses.append("成绩及格边缘，有较大提升空间")
            else:
                weaknesses.append("成绩不及格，需要重点关注和辅导")
        
        if dto.age is not None:
            if dto.age < 16:
                strengths.append("年龄较小，学习潜力大")
            elif dto.age > 18:
                weaknesses.append("年龄稍大，需要更高效的学习方法")
        
        diagnosis.strengths = strengths
        diagnosis.weaknesses = weaknesses
        
        if strengths and not weaknesses:
            diagnosis.summary = f"{dto.name} 同学表现优秀，成绩高于班级平均水平，继续保持！"
        elif weaknesses and not strengths:
            diagnosis.summary = f"{dto.name} 同学需要加强学习，建议关注以下方面：{weaknesses[0]}"
        else:
            diagnosis.summary = f"{dto.name} 同学有一定优势，但也存在不足，建议针对性改进。"
        
        self._generate_basic_advices(diagnosis, dto, stats)
    
    def _generate_basic_advices(self,
                                  diagnosis: LearningDiagnosis,
                                  dto: StudentDTO,
                                  stats: StatisticsDTO):
        """
        生成基础建议（不依赖 LLM）
        """
        advices = []
        
        if dto.score is not None:
            if dto.score < 60:
                advices.append(PersonalizedAdvice(
                    advice_id=f"ADV-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                    category=DiagnosisCategory.ACADEMIC,
                    priority=AdvicePriority.CRITICAL,
                    title="紧急：成绩不及格需要重点辅导",
                    content=f"当前成绩 {dto.score:.1f} 分，低于及格线。建议立即采取措施提升成绩。",
                    actionable_steps=[
                        "1. 与班主任沟通，了解具体薄弱环节",
                        "2. 参加课后辅导班或一对一辅导",
                        "3. 制定每日学习计划，保证学习时间",
                        "4. 每周进行一次模拟测试，检查进度"
                    ],
                    expected_outcome="1个月内成绩提升至及格线以上",
                    target_student_id=dto.student_id
                ))
            
            elif dto.score < 80:
                advices.append(PersonalizedAdvice(
                    advice_id=f"ADV-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                    category=DiagnosisCategory.ACADEMIC,
                    priority=AdvicePriority.HIGH,
                    title="成绩中等，有较大提升空间",
                    content=f"当前成绩 {dto.score:.1f} 分，需要针对性加强薄弱环节。",
                    actionable_steps=[
                        "1. 分析近期试卷，找出错题集中的知识点",
                        "2. 针对薄弱知识点进行专项练习",
                        "3. 建立错题本，定期复习",
                        "4. 适当增加练习量"
                    ],
                    expected_outcome="2个月内成绩提升至80分以上",
                    target_student_id=dto.student_id
                ))
            
            else:
                advices.append(PersonalizedAdvice(
                    advice_id=f"ADV-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                    category=DiagnosisCategory.ACADEMIC,
                    priority=AdvicePriority.LOW,
                    title="成绩优秀，继续保持并挑战更高目标",
                    content=f"当前成绩 {dto.score:.1f} 分，表现优秀！建议挑战更高难度的内容。",
                    actionable_steps=[
                        "1. 尝试更有挑战性的题目",
                        "2. 预习高年级内容",
                        "3. 参加学科竞赛或兴趣小组",
                        "4. 帮助成绩较差的同学，教学相长"
                    ],
                    expected_outcome="保持优秀成绩，拓展知识面",
                    target_student_id=dto.student_id
                ))
        
        diagnosis.advices = advices
    
    def _enhance_with_llm(self,
                           diagnosis: LearningDiagnosis,
                           dto: StudentDTO,
                           stats: StatisticsDTO):
        """
        使用 LLM 增强诊断
        """
        try:
            context = {
                "student_id": dto.student_id,
                "student_name": dto.name,
                "current_score": dto.score if dto.score else "暂无",
                "class_average": stats.average_score if stats.average_score else "暂无",
                "score_rank": diagnosis.score_rank if diagnosis.score_rank else "暂无",
                "total_students": stats.total_students if stats else "暂无",
                "strengths": diagnosis.strengths,
                "weaknesses": diagnosis.weaknesses,
            }
            
            prompt = self._config.diagnosis_template.format(**context)
            
            messages = [
                ChatMessage(role="system", content="你是一位专业的教育辅导员，擅长分析学生数据并提供个性化建议。"),
                ChatMessage(role="user", content=prompt)
            ]
            
            response = self._llm_backend.chat(messages)
            diagnosis.raw_llm_response = response.content
            
            try:
                llm_data = json.loads(response.content)
                
                if "strengths" in llm_data and llm_data["strengths"]:
                    diagnosis.strengths = list(set(diagnosis.strengths + llm_data["strengths"]))
                
                if "weaknesses" in llm_data and llm_data["weaknesses"]:
                    diagnosis.weaknesses = list(set(diagnosis.weaknesses + llm_data["weaknesses"]))
                
                if "summary" in llm_data:
                    diagnosis.summary = llm_data["summary"]
                
                if "advices" in llm_data:
                    for advice_data in llm_data["advices"]:
                        category_map = {
                            "academic": DiagnosisCategory.ACADEMIC,
                            "behavioral": DiagnosisCategory.BEHAVIORAL,
                            "attendance": DiagnosisCategory.ATTENDANCE,
                            "comprehensive": DiagnosisCategory.COMPREHENSIVE,
                        }
                        priority_map = {
                            "critical": AdvicePriority.CRITICAL,
                            "high": AdvicePriority.HIGH,
                            "medium": AdvicePriority.MEDIUM,
                            "low": AdvicePriority.LOW,
                        }
                        
                        advice = PersonalizedAdvice(
                            advice_id=f"LLM-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                            category=category_map.get(advice_data.get("category", "academic"), DiagnosisCategory.ACADEMIC),
                            priority=priority_map.get(advice_data.get("priority", "medium"), AdvicePriority.MEDIUM),
                            title=advice_data.get("title", "学习建议"),
                            content=advice_data.get("content", ""),
                            actionable_steps=advice_data.get("actionable_steps", []),
                            expected_outcome=advice_data.get("expected_outcome", ""),
                            target_student_id=dto.student_id
                        )
                        diagnosis.advices.append(advice)
            
            except json.JSONDecodeError:
                pass
        
        except Exception as e:
            pass
    
    def get_class_report(self, use_llm: bool = True) -> str:
        """
        生成班级整体报告
        
        Args:
            use_llm: 是否使用 LLM
            
        Returns:
            str: 班级报告文本
        """
        stats = self._student_service.get_statistics()
        students = self._student_service.list_all_students()
        
        lines = [
            f"# 📊 班级整体分析报告",
            f"",
            f"## 基本统计",
            f"- **学生总数：** {stats.total_students} 人",
            f"- **平均分：** {stats.average_score:.1f} 分",
            f"- **最高分：** {stats.max_score:.1f} 分",
            f"- **最低分：** {stats.min_score:.1f} 分",
            f"- **及格人数：** {stats.pass_count} 人",
            f"- **及格率：** {stats.pass_rate:.1f}%",
            f"",
        ]
        
        failing_students = [s for s in students if s.score is not None and s.score < 60]
        
        if failing_students:
            lines.append("## ⚠️ 需要关注的学生")
            for s in failing_students:
                lines.append(f"- **{s.student_id} - {s.name}**：{s.score:.1f} 分")
            lines.append("")
        
        if use_llm and self._config.enable_llm:
            context = f"""
班级统计：
- 学生总数：{stats.total_students} 人
- 平均分：{stats.average_score:.1f} 分
- 及格率：{stats.pass_rate:.1f}%
- 不及格人数：{len(failing_students)} 人

请作为教育顾问，对班级整体情况进行分析，并提供班级层面的教学建议。
"""
            
            messages = [
                ChatMessage(role="system", content="你是一位资深的教育分析专家。"),
                ChatMessage(role="user", content=context)
            ]
            
            response = self._llm_backend.chat(messages)
            
            lines.append("## 💡 AI 分析建议")
            lines.append(response.content)
        
        return "\n".join(lines)
    
    def get_usage_stats(self) -> Dict[str, Any]:
        """
        获取使用统计
        """
        return {
            "diagnosis_count": self._diagnosis_count,
            "llm_calls": self._llm_backend.call_count,
            "llm_total_tokens": self._llm_backend.total_tokens,
        }
