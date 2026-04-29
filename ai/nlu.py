from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Tuple, Pattern
from dataclasses import dataclass, field
from enum import Enum
import re


class IntentType(Enum):
    """意图类型枚举"""
    QUERY_STUDENT = "query_student"
    QUERY_STATISTICS = "query_statistics"
    QUERY_FAILING = "query_failing"
    QUERY_SCORE_RANK = "query_score_rank"
    ADD_STUDENT = "add_student"
    DELETE_STUDENT = "delete_student"
    UPDATE_STUDENT = "update_student"
    IMPORT_DATA = "import_data"
    EXPORT_DATA = "export_data"
    VIEW_AUDIT_LOG = "view_audit_log"
    VIEW_RECYCLE_BIN = "view_recycle_bin"
    QUERY_ATTENDANCE = "query_attendance"
    GET_DIAGNOSIS = "get_diagnosis"
    GET_ADVICE = "get_advice"
    SHOW_MENU = "show_menu"
    HELP = "help"
    UNKNOWN = "unknown"


class EntityType(Enum):
    """实体类型枚举"""
    STUDENT_ID = "student_id"
    STUDENT_NAME = "student_name"
    SCORE = "score"
    AGE = "age"
    DATE = "date"
    SUBJECT = "subject"
    CLASS_NAME = "class_name"
    GRADE = "grade"
    OPERATOR = "operator"


@dataclass
class Entity:
    """实体数据"""
    entity_type: EntityType
    value: Any
    text: str
    start_index: int
    end_index: int


@dataclass
class IntentResult:
    """意图识别结果"""
    intent_type: IntentType
    confidence: float
    entities: List[Entity] = field(default_factory=list)
    slots: Dict[str, Any] = field(default_factory=dict)
    raw_text: str = ""
    execution_params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Slot:
    """槽位定义"""
    name: str
    entity_type: EntityType
    required: bool = False
    default_value: Any = None
    patterns: List[str] = field(default_factory=list)


@dataclass
class IntentDefinition:
    """意图定义"""
    intent_type: IntentType
    keywords: List[str] = field(default_factory=list)
    patterns: List[str] = field(default_factory=list)
    slots: List[Slot] = field(default_factory=list)
    required_slots: List[str] = field(default_factory=list)
    description: str = ""


class NLUEngine(ABC):
    """
    自然语言理解引擎抽象基类
    """
    
    @abstractmethod
    def parse(self, text: str) -> IntentResult:
        """
        解析自然语言文本
        
        Args:
            text: 用户输入的自然语言文本
            
        Returns:
            IntentResult: 意图识别结果
        """
        pass
    
    @abstractmethod
    def extract_entities(self, text: str) -> List[Entity]:
        """
        从文本中提取实体
        
        Args:
            text: 输入文本
            
        Returns:
            List[Entity]: 实体列表
        """
        pass
    
    @abstractmethod
    def classify_intent(self, text: str, entities: List[Entity]) -> Tuple[IntentType, float]:
        """
        分类意图
        
        Args:
            text: 输入文本
            entities: 提取的实体
            
        Returns:
            Tuple[IntentType, float]: 意图类型和置信度
        """
        pass


class SimpleNLUEngine(NLUEngine):
    """
    简单规则式 NLU 引擎
    
    基于关键词匹配和正则表达式的意图识别
    适合演示和简单场景，生产环境建议使用真实 LLM
    """
    
    def __init__(self):
        self._intent_definitions: Dict[IntentType, IntentDefinition] = {}
        self._entity_patterns: Dict[EntityType, List[Pattern]] = {}
        self._setup_intents()
        self._setup_entity_patterns()
    
    def _setup_intents(self):
        """设置意图定义"""
        
        self._intent_definitions[IntentType.QUERY_STUDENT] = IntentDefinition(
            intent_type=IntentType.QUERY_STUDENT,
            keywords=["查", "找", "搜索", "查询", "学生", "信息"],
            description="查询学生信息",
            slots=[
                Slot(name="student_id", entity_type=EntityType.STUDENT_ID, required=False),
                Slot(name="student_name", entity_type=EntityType.STUDENT_NAME, required=False)
            ]
        )
        
        self._intent_definitions[IntentType.QUERY_STATISTICS] = IntentDefinition(
            intent_type=IntentType.QUERY_STATISTICS,
            keywords=["统计", "平均", "最高分", "最低分", "平均分", "班级"],
            description="查询统计数据",
            slots=[
                Slot(name="stat_type", entity_type=EntityType.OPERATOR, required=False)
            ]
        )
        
        self._intent_definitions[IntentType.QUERY_FAILING] = IntentDefinition(
            intent_type=IntentType.QUERY_FAILING,
            keywords=["不及格", "挂科", "差", "低", "差等生"],
            description="查询不及格学生",
            slots=[
                Slot(name="threshold", entity_type=EntityType.SCORE, required=False, default_value=60)
            ]
        )
        
        self._intent_definitions[IntentType.QUERY_SCORE_RANK] = IntentDefinition(
            intent_type=IntentType.QUERY_SCORE_RANK,
            keywords=["排名", "排行", "排序", "前"],
            description="查询成绩排名",
            slots=[
                Slot(name="top_n", entity_type=EntityType.AGE, required=False, default_value=10),
                Slot(name="order", entity_type=EntityType.OPERATOR, required=False)
            ]
        )
        
        self._intent_definitions[IntentType.ADD_STUDENT] = IntentDefinition(
            intent_type=IntentType.ADD_STUDENT,
            keywords=["添加", "新增", "录入", "加"],
            description="添加学生",
            slots=[
                Slot(name="student_id", entity_type=EntityType.STUDENT_ID, required=True),
                Slot(name="student_name", entity_type=EntityType.STUDENT_NAME, required=True),
                Slot(name="age", entity_type=EntityType.AGE, required=False),
                Slot(name="score", entity_type=EntityType.SCORE, required=False)
            ],
            required_slots=["student_id", "student_name"]
        )
        
        self._intent_definitions[IntentType.DELETE_STUDENT] = IntentDefinition(
            intent_type=IntentType.DELETE_STUDENT,
            keywords=["删除", "移除", "删掉", "删"],
            description="删除学生",
            slots=[
                Slot(name="student_id", entity_type=EntityType.STUDENT_ID, required=False),
                Slot(name="student_name", entity_type=EntityType.STUDENT_NAME, required=False)
            ]
        )
        
        self._intent_definitions[IntentType.UPDATE_STUDENT] = IntentDefinition(
            intent_type=IntentType.UPDATE_STUDENT,
            keywords=["修改", "更新", "编辑", "改"],
            description="修改学生信息",
            slots=[
                Slot(name="student_id", entity_type=EntityType.STUDENT_ID, required=True),
                Slot(name="student_name", entity_type=EntityType.STUDENT_NAME, required=False),
                Slot(name="age", entity_type=EntityType.AGE, required=False),
                Slot(name="score", entity_type=EntityType.SCORE, required=False)
            ],
            required_slots=["student_id"]
        )
        
        self._intent_definitions[IntentType.IMPORT_DATA] = IntentDefinition(
            intent_type=IntentType.IMPORT_DATA,
            keywords=["导入", "批量", "读取"],
            description="导入数据",
            slots=[
                Slot(name="file_path", entity_type=EntityType.OPERATOR, required=False)
            ]
        )
        
        self._intent_definitions[IntentType.EXPORT_DATA] = IntentDefinition(
            intent_type=IntentType.EXPORT_DATA,
            keywords=["导出", "保存", "备份"],
            description="导出数据",
            slots=[]
        )
        
        self._intent_definitions[IntentType.QUERY_ATTENDANCE] = IntentDefinition(
            intent_type=IntentType.QUERY_ATTENDANCE,
            keywords=["考勤", "出勤", "迟到", "旷课", "打卡"],
            description="查询考勤",
            slots=[
                Slot(name="date", entity_type=EntityType.DATE, required=False)
            ]
        )
        
        self._intent_definitions[IntentType.GET_DIAGNOSIS] = IntentDefinition(
            intent_type=IntentType.GET_DIAGNOSIS,
            keywords=["诊断", "分析", "报告"],
            description="获取学习诊断",
            slots=[
                Slot(name="student_id", entity_type=EntityType.STUDENT_ID, required=False),
                Slot(name="student_name", entity_type=EntityType.STUDENT_NAME, required=False)
            ]
        )
        
        self._intent_definitions[IntentType.GET_ADVICE] = IntentDefinition(
            intent_type=IntentType.GET_ADVICE,
            keywords=["建议", "提升", "改进", "帮助", "辅导"],
            description="获取学习建议",
            slots=[
                Slot(name="student_id", entity_type=EntityType.STUDENT_ID, required=False),
                Slot(name="student_name", entity_type=EntityType.STUDENT_NAME, required=False)
            ]
        )
        
        self._intent_definitions[IntentType.SHOW_MENU] = IntentDefinition(
            intent_type=IntentType.SHOW_MENU,
            keywords=["菜单", "选项", "功能"],
            description="显示菜单",
            slots=[]
        )
        
        self._intent_definitions[IntentType.HELP] = IntentDefinition(
            intent_type=IntentType.HELP,
            keywords=["帮助", "怎么用", "怎么操作", "教程"],
            description="显示帮助",
            slots=[]
        )
    
    def _setup_entity_patterns(self):
        """设置实体提取模式"""
        
        self._entity_patterns[EntityType.STUDENT_ID] = [
            re.compile(r'[Ss]\d{3,6}'),
            re.compile(r'(?<![\d.])\d{3,6}(?![\d.])'),
        ]
        
        self._entity_patterns[EntityType.SCORE] = [
            re.compile(r'(?<![Ss\d])\d{1,3}\s*[分点]'),
            re.compile(r'(?<![Ss\d])\d{1,3}\.\d{1,2}\s*[分点]?'),
            re.compile(r'成绩\s*[为是]?\s*(\d{1,3}(?:\.\d{1,2})?)'),
        ]
        
        self._entity_patterns[EntityType.AGE] = [
            re.compile(r'(\d{1,2})\s*[岁年]'),
            re.compile(r'年龄\s*[：:]\s*(\d{1,2})'),
        ]
        
        self._entity_patterns[EntityType.DATE] = [
            re.compile(r'(\d{4}[-/年]\d{1,2}[-/月]\d{1,2})'),
            re.compile(r'(\d{1,2}[-/月]\d{1,2})'),
            re.compile(r'今天|昨天|前天|本周|上周|本月|上月'),
        ]
    
    def extract_entities(self, text: str) -> List[Entity]:
        """
        从文本中提取实体
        
        Args:
            text: 输入文本
            
        Returns:
            List[Entity]: 实体列表
        """
        entities = []
        
        for entity_type, patterns in self._entity_patterns.items():
            for pattern in patterns:
                for match in pattern.finditer(text):
                    entity = Entity(
                        entity_type=entity_type,
                        value=self._parse_entity_value(entity_type, match.group()),
                        text=match.group(),
                        start_index=match.start(),
                        end_index=match.end()
                    )
                    entities.append(entity)
        
        name_entities = self._extract_name_entities(text, entities)
        entities.extend(name_entities)
        
        entities.sort(key=lambda e: e.start_index)
        
        return self._deduplicate_entities(entities)
    
    def _extract_name_entities(self, text: str, existing_entities: List[Entity]) -> List[Entity]:
        """
        尝试提取学生姓名（中文姓名）
        
        优先匹配"姓名XXX"、"名字XXX"等格式，然后匹配其他中文字符
        """
        entities = []
        
        name_prefix_pattern = re.compile(r'(?:姓名|名字|学生)[：:，,]?\s*([\u4e00-\u9fa5]{2,4})')
        for match in name_prefix_pattern.finditer(text):
            matched_text = match.group(1)
            start_idx = match.start(1)
            end_idx = match.end(1)
            
            is_overlapping = False
            for entity in existing_entities:
                if (start_idx < entity.end_index and 
                    end_idx > entity.start_index):
                    is_overlapping = True
                    break
            
            if not is_overlapping:
                entity = Entity(
                    entity_type=EntityType.STUDENT_NAME,
                    value=matched_text,
                    text=matched_text,
                    start_index=start_idx,
                    end_index=end_idx
                )
                entities.append(entity)
        
        if not entities:
            name_pattern = re.compile(r'[\u4e00-\u9fa5]{2,4}')
            
            for match in name_pattern.finditer(text):
                matched_text = match.group()
                
                is_overlapping = False
                for entity in existing_entities:
                    if (match.start() < entity.end_index and 
                        match.end() > entity.start_index):
                        is_overlapping = True
                        break
                
                for entity in entities:
                    if (match.start() < entity.end_index and 
                        match.end() > entity.start_index):
                        is_overlapping = True
                        break
                
                stop_words = ["统计", "平均", "查询", "删除", "修改", "添加", "学生", 
                              "成绩", "年龄", "学号", "考勤", "诊断", "建议", "不及格",
                              "姓名", "名字", "查看", "帮我", "给我", "我要", "需要",
                              "什么", "怎么", "如何", "多少", "几个", "哪些"]
                if any(word in matched_text for word in stop_words):
                    continue
                
                if not is_overlapping:
                    entity = Entity(
                        entity_type=EntityType.STUDENT_NAME,
                        value=matched_text,
                        text=matched_text,
                        start_index=match.start(),
                        end_index=match.end()
                    )
                    entities.append(entity)
        
        return entities
    
    def _parse_entity_value(self, entity_type: EntityType, text: str) -> Any:
        """解析实体值"""
        if entity_type == EntityType.SCORE:
            try:
                return float(re.search(r'\d+(\.\d+)?', text).group())
            except:
                return text
        
        elif entity_type == EntityType.AGE:
            try:
                return int(re.search(r'\d+', text).group())
            except:
                return text
        
        elif entity_type == EntityType.STUDENT_ID:
            return text.upper() if text[0].lower() == 's' else f"S{text}"
        
        return text
    
    def _deduplicate_entities(self, entities: List[Entity]) -> List[Entity]:
        """去重实体"""
        seen = set()
        result = []
        
        for entity in entities:
            key = (entity.entity_type, entity.start_index, entity.end_index)
            if key not in seen:
                seen.add(key)
                result.append(entity)
        
        return result
    
    def classify_intent(self, text: str, entities: List[Entity]) -> Tuple[IntentType, float]:
        """
        分类意图
        
        Args:
            text: 输入文本
            entities: 提取的实体
            
        Returns:
            Tuple[IntentType, float]: 意图类型和置信度
        """
        text_lower = text.lower()
        
        scores: Dict[IntentType, float] = {}
        
        for intent_type, definition in self._intent_definitions.items():
            score = 0.0
            
            for keyword in definition.keywords:
                if keyword.lower() in text_lower:
                    score += 1.0
            
            if score > 0:
                scores[intent_type] = score / len(definition.keywords) if definition.keywords else score
        
        if not scores:
            return IntentType.UNKNOWN, 0.0
        
        best_intent = max(scores.items(), key=lambda x: x[1])
        
        if best_intent[1] < 0.3:
            return IntentType.UNKNOWN, best_intent[1]
        
        return best_intent[0], best_intent[1]
    
    def parse(self, text: str) -> IntentResult:
        """
        解析自然语言文本
        
        Args:
            text: 用户输入的自然语言文本
            
        Returns:
            IntentResult: 意图识别结果
        """
        entities = self.extract_entities(text)
        
        intent_type, confidence = self.classify_intent(text, entities)
        
        slots = {}
        execution_params = {}
        
        if intent_type in self._intent_definitions:
            definition = self._intent_definitions[intent_type]
            
            for slot in definition.slots:
                for entity in entities:
                    if entity.entity_type == slot.entity_type:
                        slots[slot.name] = entity.value
                        break
                
                if slot.name not in slots and slot.default_value is not None:
                    slots[slot.name] = slot.default_value
        
        execution_params = self._build_execution_params(intent_type, entities, slots)
        
        return IntentResult(
            intent_type=intent_type,
            confidence=confidence,
            entities=entities,
            slots=slots,
            raw_text=text,
            execution_params=execution_params
        )
    
    def _build_execution_params(self, 
                                  intent_type: IntentType,
                                  entities: List[Entity],
                                  slots: Dict[str, Any]) -> Dict[str, Any]:
        """
        构建执行参数（用于传递给 Service 层）
        """
        params = {}
        
        if intent_type in [IntentType.QUERY_STUDENT, 
                           IntentType.DELETE_STUDENT,
                           IntentType.GET_DIAGNOSIS,
                           IntentType.GET_ADVICE]:
            for entity in entities:
                if entity.entity_type == EntityType.STUDENT_ID:
                    params["student_id"] = entity.value
                    break
            
            if "student_id" not in params:
                for entity in entities:
                    if entity.entity_type == EntityType.STUDENT_NAME:
                        params["student_name"] = entity.value
                        break
        
        elif intent_type == IntentType.ADD_STUDENT:
            for entity in entities:
                if entity.entity_type == EntityType.STUDENT_ID:
                    params["student_id"] = entity.value
                elif entity.entity_type == EntityType.STUDENT_NAME:
                    params["name"] = entity.value
                elif entity.entity_type == EntityType.AGE:
                    params["age"] = entity.value
                elif entity.entity_type == EntityType.SCORE:
                    params["score"] = entity.value
        
        elif intent_type == IntentType.UPDATE_STUDENT:
            for entity in entities:
                if entity.entity_type == EntityType.STUDENT_ID:
                    params["student_id"] = entity.value
                elif entity.entity_type == EntityType.STUDENT_NAME:
                    params["name"] = entity.value
                elif entity.entity_type == EntityType.AGE:
                    params["age"] = entity.value
                elif entity.entity_type == EntityType.SCORE:
                    params["score"] = entity.value
        
        elif intent_type == IntentType.QUERY_FAILING:
            params["threshold"] = slots.get("threshold", 60)
        
        elif intent_type == IntentType.QUERY_SCORE_RANK:
            params["top_n"] = slots.get("top_n", 10)
            params["descending"] = True
        
        return params
