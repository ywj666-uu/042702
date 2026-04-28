from abc import ABC, abstractmethod
from typing import Optional, Any, Dict, TypeVar, Generic, List, Callable, Type
from dataclasses import dataclass, field
from enum import Enum


T = TypeVar('T')


class InputComponent(ABC, Generic[T]):
    """
    输入组件抽象基类
    
    定义所有输入组件的统一接口：
    - render(): 渲染组件，获取用户输入
    - get_value(): 获取输入值
    """
    
    @abstractmethod
    def render(self) -> None:
        """
        渲染组件，展示给用户并获取输入
        
        实现时应该：
        1. 显示提示信息
        2. 等待用户输入
        3. 验证输入（如果配置了验证器）
        4. 支持重试机制
        """
        pass
    
    @abstractmethod
    def get_value(self) -> Optional[T]:
        """
        获取用户输入的值
        
        Returns:
            用户输入的值，或 None（如果输入被取消或失败）
        """
        pass
    
    @property
    @abstractmethod
    def label(self) -> str:
        """组件标签（用于表单展示）"""
        pass
    
    @property
    @abstractmethod
    def is_valid(self) -> bool:
        """输入是否有效"""
        pass
    
    @property
    @abstractmethod
    def is_cancelled(self) -> bool:
        """用户是否取消了输入"""
        pass


class DisplayComponent(ABC):
    """
    展示组件抽象基类
    
    定义所有展示组件的统一接口：
    - render(): 渲染展示内容
    """
    
    @abstractmethod
    def render(self, data: Any) -> None:
        """
        渲染数据到终端
        
        Args:
            data: 要展示的数据
        """
        pass


class DialogResult(Enum):
    """对话框结果枚举"""
    OK = "ok"
    CANCEL = "cancel"
    YES = "yes"
    NO = "no"


@dataclass
class FormField:
    """表单字段定义"""
    name: str
    label: str
    component_type: Type[InputComponent]
    required: bool = True
    default_value: Optional[Any] = None
    validators: List[Callable[[Any], bool]] = field(default_factory=list)
    help_text: str = ""
    
    def create_component(self, **kwargs) -> InputComponent:
        """根据定义创建组件实例"""
        merged_kwargs = {
            "label": self.label,
            "required": self.required,
            **kwargs
        }
        if self.default_value is not None:
            merged_kwargs["default_value"] = self.default_value
        
        return self.component_type(**merged_kwargs)


class InputComponentFactory(ABC):
    """
    输入组件工厂抽象基类
    
    通过依赖注入，可以在测试时替换为模拟实现
    """
    
    @abstractmethod
    def create_text_input(self, 
                          prompt: str,
                          label: str = "",
                          required: bool = True,
                          allow_empty: bool = False,
                          default_value: Optional[str] = None,
                          max_retries: int = 3,
                          validator: Optional[Callable[[str], bool]] = None) -> InputComponent[str]:
        """创建文本输入组件"""
        pass
    
    @abstractmethod
    def create_int_input(self,
                         prompt: str,
                         label: str = "",
                         required: bool = True,
                         min_value: Optional[int] = None,
                         max_value: Optional[int] = None,
                         default_value: Optional[int] = None,
                         max_retries: int = 3) -> InputComponent[int]:
        """创建整数输入组件"""
        pass
    
    @abstractmethod
    def create_float_input(self,
                           prompt: str,
                           label: str = "",
                           required: bool = True,
                           min_value: Optional[float] = None,
                           max_value: Optional[float] = None,
                           default_value: Optional[float] = None,
                           max_retries: int = 3) -> InputComponent[float]:
        """创建浮点数输入组件"""
        pass
    
    @abstractmethod
    def create_confirm_dialog(self,
                              message: str,
                              default_value: bool = False,
                              danger: bool = False) -> InputComponent[bool]:
        """创建确认对话框"""
        pass


class AbstractController(ABC):
    """
    控制器抽象基类
    
    定义控制器的统一接口
    """
    
    @property
    @abstractmethod
    def service(self) -> Any:
        """关联的服务层实例"""
        pass
    
    @property
    @abstractmethod
    def component_factory(self) -> InputComponentFactory:
        """组件工厂"""
        pass
    
    @abstractmethod
    def run(self) -> None:
        """运行控制器主循环"""
        pass
    
    @abstractmethod
    def handle_action(self, action_id: str, **kwargs) -> Any:
        """
        处理指定动作
        
        Args:
            action_id: 动作标识
            **kwargs: 动作参数
            
        Returns:
            动作执行结果
        """
        pass
