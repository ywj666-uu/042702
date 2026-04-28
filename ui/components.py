import sys
from typing import Optional, Any, List, Dict, Callable, TypeVar, Generic
from dataclasses import dataclass, field

from core import (
    ValidationError,
    OperationCancelledError
)
from utils import (
    safe_input,
    safe_input_with_default,
    input_int,
    input_int_with_default,
    input_float,
    input_float_with_default,
    input_yes_no,
    input_password
)

from .abc import (
    InputComponent,
    DisplayComponent,
    InputComponentFactory,
    DialogResult
)


T = TypeVar('T')


@dataclass
class InputState:
    """输入组件状态"""
    is_valid: bool = False
    is_cancelled: bool = False
    error_message: Optional[str] = None


class BaseInputComponent(InputComponent[T], Generic[T]):
    """
    输入组件基类
    
    实现通用的状态管理和属性访问
    """
    
    def __init__(self,
                 prompt: str,
                 label: str = "",
                 required: bool = True,
                 default_value: Optional[T] = None,
                 max_retries: int = 3,
                 validator: Optional[Callable[[Any], bool]] = None):
        self._prompt = prompt
        self._label = label
        self._required = required
        self._default_value = default_value
        self._max_retries = max_retries
        self._validator = validator
        
        self._value: Optional[T] = None
        self._state = InputState()
    
    @property
    def label(self) -> str:
        return self._label or self._prompt
    
    @property
    def is_valid(self) -> bool:
        return self._state.is_valid
    
    @property
    def is_cancelled(self) -> bool:
        return self._state.is_cancelled
    
    def get_value(self) -> Optional[T]:
        return self._value
    
    def _set_valid(self, value: T) -> None:
        self._value = value
        self._state.is_valid = True
        self._state.is_cancelled = False
    
    def _set_cancelled(self, message: str = "输入已取消") -> None:
        self._value = None
        self._state.is_valid = False
        self._state.is_cancelled = True
        self._state.error_message = message


class TextInput(BaseInputComponent[str]):
    """
    文本输入组件
    
    实现 InputComponent[str] 接口
    """
    
    def __init__(self,
                 prompt: str,
                 label: str = "",
                 required: bool = True,
                 allow_empty: bool = False,
                 default_value: Optional[str] = None,
                 max_retries: int = 3,
                 validator: Optional[Callable[[str], bool]] = None):
        super().__init__(
            prompt=prompt,
            label=label,
            required=required,
            default_value=default_value,
            max_retries=max_retries,
            validator=validator
        )
        self._allow_empty = allow_empty
    
    def render(self) -> None:
        display_prompt = self._prompt
        if self._label:
            display_prompt = f"{self._label}: {self._prompt}"
        
        if self._default_value is not None:
            value = safe_input_with_default(
                display_prompt,
                default_value=self._default_value,
                allow_empty=self._allow_empty,
                validator=self._validator,
                max_retries=self._max_retries
            )
        else:
            value = safe_input(
                display_prompt,
                allow_empty=self._allow_empty,
                validator=self._validator,
                error_msg="输入无效",
                max_retries=self._max_retries
            )
        
        if value is None:
            self._set_cancelled("输入取消或超过重试次数")
        else:
            self._set_valid(value)


class IntInput(BaseInputComponent[int]):
    """
    整数输入组件
    
    实现 InputComponent[int] 接口
    """
    
    def __init__(self,
                 prompt: str,
                 label: str = "",
                 required: bool = True,
                 min_value: Optional[int] = None,
                 max_value: Optional[int] = None,
                 default_value: Optional[int] = None,
                 allow_empty: bool = False,
                 max_retries: int = 3):
        super().__init__(
            prompt=prompt,
            label=label,
            required=required,
            default_value=default_value,
            max_retries=max_retries
        )
        self._min_value = min_value
        self._max_value = max_value
        self._allow_empty = allow_empty
    
    def render(self) -> None:
        display_prompt = self._prompt
        if self._min_value is not None and self._max_value is not None:
            display_prompt = f"{self._prompt} ({self._min_value}-{self._max_value})"
        
        if self._default_value is not None:
            value = input_int_with_default(
                display_prompt,
                default_value=self._default_value,
                min_val=self._min_value,
                max_val=self._max_value,
                max_attempts=self._max_retries
            )
        else:
            value = input_int(
                display_prompt,
                min_val=self._min_value,
                max_val=self._max_value,
                allow_empty=self._allow_empty,
                max_attempts=self._max_retries
            )
        
        if value is None and self._required:
            self._set_cancelled("输入取消或无效")
        else:
            self._set_valid(value)


class FloatInput(BaseInputComponent[float]):
    """
    浮点数输入组件
    
    实现 InputComponent[float] 接口
    """
    
    def __init__(self,
                 prompt: str,
                 label: str = "",
                 required: bool = True,
                 min_value: Optional[float] = None,
                 max_value: Optional[float] = None,
                 default_value: Optional[float] = None,
                 allow_empty: bool = False,
                 max_retries: int = 3):
        super().__init__(
            prompt=prompt,
            label=label,
            required=required,
            default_value=default_value,
            max_retries=max_retries
        )
        self._min_value = min_value
        self._max_value = max_value
        self._allow_empty = allow_empty
    
    def render(self) -> None:
        display_prompt = self._prompt
        if self._min_value is not None and self._max_value is not None:
            display_prompt = f"{self._prompt} ({self._min_value}-{self._max_value})"
        
        if self._default_value is not None:
            value = input_float_with_default(
                display_prompt,
                default_value=self._default_value,
                min_val=self._min_value,
                max_val=self._max_value,
                max_attempts=self._max_retries
            )
        else:
            value = input_float(
                display_prompt,
                min_val=self._min_value,
                max_val=self._max_value,
                allow_empty=self._allow_empty,
                max_attempts=self._max_retries
            )
        
        if value is None and self._required:
            self._set_cancelled("输入取消或无效")
        else:
            self._set_valid(value)


class ConfirmDialog(BaseInputComponent[bool]):
    """
    确认对话框组件
    
    实现 InputComponent[bool] 接口
    """
    
    def __init__(self,
                 message: str,
                 default_value: bool = False,
                 danger: bool = False,
                 label: str = ""):
        super().__init__(
            prompt=message,
            label=label,
            required=True,
            default_value=default_value,
            max_retries=3
        )
        self._danger = danger
    
    def render(self) -> None:
        if self._danger:
            print("\n" + "!" * 50)
            print(f"[危险操作] {self._prompt}")
            print("!" * 50)
        
        value = input_yes_no(
            self._prompt,
            default_value=self._default_value
        )
        
        self._set_valid(value)


class PasswordInput(BaseInputComponent[str]):
    """
    密码输入组件（隐藏输入）
    """
    
    def __init__(self,
                 prompt: str = "请输入密码",
                 label: str = "密码",
                 required: bool = True,
                 min_length: int = 1,
                 max_retries: int = 3):
        super().__init__(
            prompt=prompt,
            label=label,
            required=required,
            max_retries=max_retries
        )
        self._min_length = min_length
    
    def render(self) -> None:
        value = input_password(
            prompt=self._prompt,
            min_length=self._min_length,
            max_attempts=self._max_retries
        )
        
        if value is None:
            self._set_cancelled("密码输入取消")
        else:
            self._set_valid(value)


class ConsoleInputComponentFactory(InputComponentFactory):
    """
    控制台输入组件工厂
    
    创建用于控制台环境的输入组件
    """
    
    def create_text_input(self,
                          prompt: str,
                          label: str = "",
                          required: bool = True,
                          allow_empty: bool = False,
                          default_value: Optional[str] = None,
                          max_retries: int = 3,
                          validator: Optional[Callable[[str], bool]] = None) -> InputComponent[str]:
        return TextInput(
            prompt=prompt,
            label=label,
            required=required,
            allow_empty=allow_empty,
            default_value=default_value,
            max_retries=max_retries,
            validator=validator
        )
    
    def create_int_input(self,
                         prompt: str,
                         label: str = "",
                         required: bool = True,
                         min_value: Optional[int] = None,
                         max_value: Optional[int] = None,
                         default_value: Optional[int] = None,
                         max_retries: int = 3) -> InputComponent[int]:
        return IntInput(
            prompt=prompt,
            label=label,
            required=required,
            min_value=min_value,
            max_value=max_value,
            default_value=default_value,
            max_retries=max_retries
        )
    
    def create_float_input(self,
                           prompt: str,
                           label: str = "",
                           required: bool = True,
                           min_value: Optional[float] = None,
                           max_value: Optional[float] = None,
                           default_value: Optional[float] = None,
                           max_retries: int = 3) -> InputComponent[float]:
        return FloatInput(
            prompt=prompt,
            label=label,
            required=required,
            min_value=min_value,
            max_value=max_value,
            default_value=default_value,
            max_retries=max_retries
        )
    
    def create_confirm_dialog(self,
                              message: str,
                              default_value: bool = False,
                              danger: bool = False) -> InputComponent[bool]:
        return ConfirmDialog(
            message=message,
            default_value=default_value,
            danger=danger
        )


class MenuRenderer(DisplayComponent):
    """
    菜单渲染器
    
    实现 DisplayComponent 接口
    """
    
    def __init__(self, app_name: str, version: str = "1.0.0"):
        self.app_name = app_name
        self.version = version
    
    def render_header(self, context: Dict[str, Any]) -> None:
        print("=" * 60)
        print(f"           {self.app_name} v{self.version}")
        print("=" * 60)
        
        if context.get("current_user"):
            user = context["current_user"]
            role = context.get("current_role")
            role_name = role.name if role else "unknown"
            print(f"当前用户: {user.get_display_name()} ({role_name})")
        
        if context.get("storage_type"):
            print(f"当前存储: {context['storage_type'].upper()}")
        
        if context.get("storage_path"):
            print(f"存储路径: {context['storage_path']}")
        
        if context.get("recycle_count", 0) > 0:
            print(f"回收站: {context['recycle_count']} 条记录")
        
        print("=" * 60)
    
    def render_menu_group(self, group_name: str, items: List[Dict[str, Any]]) -> None:
        print(f"--- {group_name} ---")
        for item in items:
            print(f"{item['index']}. {item['label']}")
        print()
    
    def render(self, 
               grouped_items: Dict[str, List[Dict[str, Any]]],
               context: Dict[str, Any]) -> None:
        self.render_header(context)
        
        for group_name, items in grouped_items.items():
            if items:
                self.render_menu_group(group_name, items)
        
        print("0. 退出系统")
        print("=" * 60)


class TableRenderer(DisplayComponent):
    """
    表格渲染器
    
    实现 DisplayComponent 接口
    """
    
    def __init__(self, columns: List[Dict[str, Any]]):
        self.columns = columns
    
    def _format_value(self, value: Any, col_config: Dict[str, Any]) -> str:
        if value is None:
            return "N/A"
        
        if col_config.get("hide_value", False):
            return "***"
        
        formatter = col_config.get("formatter")
        if formatter:
            return formatter(value)
        
        return str(value)
    
    def render(self, data: Any) -> None:
        if isinstance(data, dict):
            rows = data.get("rows", [])
            title = data.get("title", "")
        else:
            rows = data
            title = ""
        
        if title:
            print(f"\n--- {title} ---")
        
        if not rows:
            print("暂无数据")
            return
        
        headers = [col.get("label", col["key"]) for col in self.columns]
        widths = [col.get("width", 15) for col in self.columns]
        
        format_str = "".join(f"{{:<{w}}}" for w in widths)
        
        print("-" * sum(widths))
        print(format_str.format(*headers))
        print("-" * sum(widths))
        
        for row in rows:
            display_values = []
            for col_config in self.columns:
                key = col_config["key"]
                value = row.get(key)
                
                hide_condition = col_config.get("hide_condition")
                should_hide = False
                if hide_condition:
                    try:
                        should_hide = hide_condition(value, row)
                    except Exception:
                        should_hide = False
                
                if col_config.get("hide_value", False) or should_hide:
                    display_values.append("***")
                else:
                    display_values.append(self._format_value(value, col_config))
            
            print(format_str.format(*display_values))
        
        print("-" * sum(widths))


class StudentTableRenderer(TableRenderer):
    """学生表格渲染器"""
    
    def __init__(self, show_age: bool = True, show_score: bool = True):
        columns = [
            {"key": "student_id", "label": "学号", "width": 18},
            {"key": "name", "label": "姓名", "width": 16},
            {"key": "age", "label": "年龄", "width": 10, "hide_value": not show_age},
            {"key": "score", "label": "成绩", "width": 10, "hide_value": not show_score},
        ]
        super().__init__(columns)


class RecycledTableRenderer(TableRenderer):
    """回收站表格渲染器"""
    
    def __init__(self):
        columns = [
            {"key": "recycle_id", "label": "回收ID", "width": 28},
            {"key": "student_id", "label": "学号", "width": 14},
            {"key": "student_name", "label": "姓名", "width": 12},
            {"key": "deleted_by", "label": "删除人", "width": 12},
            {"key": "deleted_at", "label": "删除时间", "width": 20},
        ]
        super().__init__(columns)


class AuditLogTableRenderer(TableRenderer):
    """审计日志表格渲染器"""
    
    def __init__(self):
        columns = [
            {"key": "timestamp", "label": "时间", "width": 20},
            {"key": "operation_type", "label": "操作", "width": 12},
            {"key": "operator", "label": "操作人", "width": 12},
            {"key": "target_id", "label": "目标", "width": 14},
            {"key": "details_short", "label": "详情", "width": 30},
        ]
        super().__init__(columns)


def print_success(message: str) -> None:
    print(f"\n[成功] {message}")


def print_error(message: str) -> None:
    print(f"\n[错误] {message}")


def print_warning(message: str) -> None:
    print(f"\n[警告] {message}")


def print_info(message: str) -> None:
    print(f"\n[信息] {message}")


def print_divider(char: str = "=", length: int = 60) -> None:
    print(char * length)


def print_header(title: str) -> None:
    print_divider()
    print(f"--- {title} ---")
    print_divider()
