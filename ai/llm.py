from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Iterator, Optional
from dataclasses import dataclass, field
from enum import Enum
import json
import time


class LLMProvider(Enum):
    """LLM 提供商枚举"""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    BAIDU = "baidu"
    ALIBABA = "alibaba"
    LOCAL = "local"
    MOCK = "mock"


@dataclass
class LLMConfig:
    """LLM 配置"""
    provider: LLMProvider = LLMProvider.MOCK
    api_key: Optional[str] = None
    model_name: str = "gpt-3.5-turbo"
    base_url: Optional[str] = None
    max_tokens: int = 2000
    temperature: float = 0.7
    timeout: int = 60
    retry_count: int = 3
    retry_delay: float = 1.0


@dataclass
class ChatMessage:
    """聊天消息"""
    role: str
    content: str
    name: Optional[str] = None
    function_call: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        result = {
            "role": self.role,
            "content": self.content
        }
        if self.name:
            result["name"] = self.name
        if self.function_call:
            result["function_call"] = self.function_call
        return result


@dataclass
class LLMResponse:
    """LLM 响应"""
    content: str
    model: str
    usage: Dict[str, int] = field(default_factory=dict)
    finish_reason: Optional[str] = None
    raw_response: Optional[Dict[str, Any]] = None
    
    @property
    def total_tokens(self) -> int:
        return self.usage.get("total_tokens", 0)
    
    @property
    def prompt_tokens(self) -> int:
        return self.usage.get("prompt_tokens", 0)
    
    @property
    def completion_tokens(self) -> int:
        return self.usage.get("completion_tokens", 0)


class LLMBackend(ABC):
    """
    LLM 后端抽象基类
    
    定义所有 LLM 后端的统一接口
    """
    
    def __init__(self, config: Optional[LLMConfig] = None):
        self._config = config or LLMConfig()
        self._call_count = 0
        self._total_tokens = 0
    
    @abstractmethod
    def _generate(self, 
                  messages: List[ChatMessage],
                  **kwargs) -> LLMResponse:
        """
        核心生成方法 - 由子类实现
        
        Args:
            messages: 消息列表
            **kwargs: 额外参数
            
        Returns:
            LLMResponse: LLM 响应
        """
        pass
    
    @property
    def config(self) -> LLMConfig:
        return self._config
    
    @property
    def call_count(self) -> int:
        return self._call_count
    
    @property
    def total_tokens(self) -> int:
        return self._total_tokens
    
    def chat(self, 
             messages: List[ChatMessage],
             **kwargs) -> LLMResponse:
        """
        聊天接口
        
        Args:
            messages: 消息列表
            **kwargs: 额外参数
            
        Returns:
            LLMResponse: LLM 响应
        """
        response = self._generate(messages, **kwargs)
        
        self._call_count += 1
        self._total_tokens += response.total_tokens
        
        return response
    
    def chat_single(self,
                    user_message: str,
                    system_prompt: Optional[str] = None,
                    **kwargs) -> LLMResponse:
        """
        单轮聊天接口
        
        Args:
            user_message: 用户消息
            system_prompt: 系统提示
            **kwargs: 额外参数
            
        Returns:
            LLMResponse: LLM 响应
        """
        messages = []
        
        if system_prompt:
            messages.append(ChatMessage(role="system", content=system_prompt))
        
        messages.append(ChatMessage(role="user", content=user_message))
        
        return self.chat(messages, **kwargs)
    
    def generate_json(self,
                      user_message: str,
                      system_prompt: Optional[str] = None,
                      **kwargs) -> Dict[str, Any]:
        """
        生成 JSON 格式的响应
        
        Args:
            user_message: 用户消息
            system_prompt: 系统提示
            **kwargs: 额外参数
            
        Returns:
            Dict[str, Any]: 解析后的 JSON
        """
        json_prompt = "请以 JSON 格式回复，不要包含任何其他内容。"
        if system_prompt:
            system_prompt = f"{system_prompt}\n{json_prompt}"
        else:
            system_prompt = json_prompt
        
        response = self.chat_single(user_message, system_prompt, **kwargs)
        
        try:
            content = response.content.strip()
            
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
            
            return json.loads(content.strip())
        except json.JSONDecodeError as e:
            return {
                "error": "json_parse_error",
                "message": str(e),
                "raw_content": response.content
            }
    
    def reset_stats(self):
        """重置统计信息"""
        self._call_count = 0
        self._total_tokens = 0


class MockLLMBackend(LLMBackend):
    """
    Mock LLM 后端
    
    用于测试和演示，不依赖真实 API
    """
    
    def __init__(self, config: Optional[LLMConfig] = None):
        super().__init__(config or LLMConfig(provider=LLMProvider.MOCK))
        
        self._mock_responses: Dict[str, str] = {
            "不及格": "以下是上次考试不及格的同学：\n1. S001 - 张三 - 58分\n2. S003 - 王五 - 55分",
            "查成绩": "当前学生成绩统计：\n- 平均分：78.5分\n- 最高分：98分\n- 最低分：45分\n- 及格率：82%",
            "建议": "基于学生表现的学习建议：\n1. 建议成绩低于60分的同学参加课后辅导\n2. 建议中等生加强薄弱科目练习\n3. 建议优等生挑战更高难度题目",
            "考勤": "本周考勤情况：\n- 出勤人数：45人\n- 迟到人数：3人\n- 旷课人数：0人\n- 请假人数：2人",
            "添加学生": "已准备好添加学生信息，请提供：学号、姓名、年龄、成绩",
        }
        
        self._default_response = "我是 AI 辅导员，可以帮您：\n1. 查询学生成绩和统计\n2. 生成学习诊断报告\n3. 分析考勤数据\n4. 提供个性化学习建议\n\n请告诉我您需要什么帮助？"
    
    def _generate(self, 
                  messages: List[ChatMessage],
                  **kwargs) -> LLMResponse:
        if not messages:
            return LLMResponse(
                content=self._default_response,
                model="mock-model"
            )
        
        last_message = messages[-1].content.lower()
        
        response_content = self._default_response
        for keyword, content in self._mock_responses.items():
            if keyword in last_message:
                response_content = content
                break
        
        return LLMResponse(
            content=response_content,
            model="mock-model",
            usage={"total_tokens": len(response_content) // 4},
            finish_reason="stop"
        )
    
    def set_mock_response(self, keyword: str, response: str):
        """设置 Mock 响应"""
        self._mock_responses[keyword.lower()] = response


class OpenAIBackend(LLMBackend):
    """
    OpenAI 后端
    
    支持 OpenAI API 和兼容的 API
    """
    
    def __init__(self, config: Optional[LLMConfig] = None):
        super().__init__(config or LLMConfig(provider=LLMProvider.OPENAI))
        self._client = None
    
    def _get_client(self):
        if self._client is None:
            try:
                import openai
                self._client = openai.OpenAI(
                    api_key=self._config.api_key,
                    base_url=self._config.base_url
                )
            except ImportError:
                raise ImportError("请安装 openai 包: pip install openai")
        return self._client
    
    def _generate(self, 
                  messages: List[ChatMessage],
                  **kwargs) -> LLMResponse:
        client = self._get_client()
        
        formatted_messages = [msg.to_dict() for msg in messages]
        
        params = {
            "model": kwargs.get("model", self._config.model_name),
            "messages": formatted_messages,
            "max_tokens": kwargs.get("max_tokens", self._config.max_tokens),
            "temperature": kwargs.get("temperature", self._config.temperature),
        }
        
        response = client.chat.completions.create(**params)
        
        return LLMResponse(
            content=response.choices[0].message.content,
            model=response.model,
            usage={
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens
            },
            finish_reason=response.choices[0].finish_reason,
            raw_response=response.model_dump()
        )


class LocalLLMBackend(LLMBackend):
    """
    本地 LLM 后端
    
    支持 ollama、llama.cpp 等本地部署的模型
    """
    
    def __init__(self, config: Optional[LLMConfig] = None):
        super().__init__(config or LLMConfig(
            provider=LLMProvider.LOCAL,
            base_url="http://localhost:11434"
        ))
    
    def _generate(self, 
                  messages: List[ChatMessage],
                  **kwargs) -> LLMResponse:
        import requests
        
        formatted_messages = [msg.to_dict() for msg in messages]
        
        url = f"{self._config.base_url}/api/chat"
        
        payload = {
            "model": kwargs.get("model", self._config.model_name),
            "messages": formatted_messages,
            "options": {
                "num_predict": kwargs.get("max_tokens", self._config.max_tokens),
                "temperature": kwargs.get("temperature", self._config.temperature),
            },
            "stream": False
        }
        
        response = requests.post(
            url,
            json=payload,
            timeout=self._config.timeout
        )
        response.raise_for_status()
        
        data = response.json()
        
        return LLMResponse(
            content=data.get("message", {}).get("content", ""),
            model=kwargs.get("model", self._config.model_name),
            usage=data.get("eval_count", 0),
            finish_reason="stop",
            raw_response=data
        )


def create_llm_backend(
    provider: LLMProvider = LLMProvider.MOCK,
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
    base_url: Optional[str] = None,
    **kwargs
) -> LLMBackend:
    """
    创建 LLM 后端实例
    
    Args:
        provider: LLM 提供商
        api_key: API 密钥
        model_name: 模型名称
        base_url: API 基础 URL
        **kwargs: 额外参数
        
    Returns:
        LLMBackend: LLM 后端实例
    """
    config = LLMConfig(
        provider=provider,
        api_key=api_key,
        base_url=base_url,
        **kwargs
    )
    
    if model_name:
        config.model_name = model_name
    
    backend_classes = {
        LLMProvider.MOCK: MockLLMBackend,
        LLMProvider.OPENAI: OpenAIBackend,
        LLMProvider.LOCAL: LocalLLMBackend,
    }
    
    backend_class = backend_classes.get(provider, MockLLMBackend)
    return backend_class(config)
