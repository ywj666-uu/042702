import sys
from typing import Optional, Any, List, Dict, Callable, TypeVar, Generic
from abc import ABC, abstractmethod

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


T = TypeVar('T')


class UIComponent(ABC):
    @abstractmethod
    def render(self) -> None:
        pass
    
    @abstractmethod
    def get_value(self) -> Any:
        pass


class TextInput(UIComponent):
    def __init__(self,
                 prompt: str,
                 allow_empty: bool = False,
                 validator: Optional[Callable[[str], bool]] = None,
                 default_value: Optional[str] = None,
                 max_retries: int = 3):
        self.prompt = prompt
        self.allow_empty = allow_empty
        self.validator = validator
        self.default_value = default_value
        self.max_retries = max_retries
        self._value: Optional[str] = None
    
    def render(self) -> None:
        if self.default_value is not None:
            self._value = safe_input_with_default(
                self.prompt,
                default_value=self.default_value,
                allow_empty=self.allow_empty,
                validator=self.validator,
                max_retries=self.max_retries
            )
        else:
            self._value = safe_input(
                self.prompt,
                allow_empty=self.allow_empty,
                validator=self.validator,
                max_retries=self.max_retries
            )
    
    def get_value(self) -> Optional[str]:
        return self._value


class IntInput(UIComponent):
    def __init__(self,
                 prompt: str,
                 min_value: Optional[int] = None,
                 max_value: Optional[int] = None,
                 default_value: Optional[int] = None,
                 allow_empty: bool = False,
                 max_retries: int = 3):
        self.prompt = prompt
        self.min_value = min_value
        self.max_value = max_value
        self.default_value = default_value
        self.allow_empty = allow_empty
        self.max_retries = max_retries
        self._value: Optional[int] = None
    
    def render(self) -> None:
        if self.default_value is not None:
            self._value = input_int_with_default(
                self.prompt,
                default_value=self.default_value,
                min_value=self.min_value,
                max_value=self.max_value,
                allow_empty=self.allow_empty,
                max_retries=self.max_retries
            )
        else:
            self._value = input_int(
                self.prompt,
                min_value=self.min_value,
                max_value=self.max_value,
                allow_empty=self.allow_empty,
                max_retries=self.max_retries
            )
    
    def get_value(self) -> Optional[int]:
        return self._value


class FloatInput(UIComponent):
    def __init__(self,
                 prompt: str,
                 min_value: Optional[float] = None,
                 max_value: Optional[float] = None,
                 default_value: Optional[float] = None,
                 allow_empty: bool = False,
                 max_retries: int = 3):
        self.prompt = prompt
        self.min_value = min_value
        self.max_value = max_value
        self.default_value = default_value
        self.allow_empty = allow_empty
        self.max_retries = max_retries
        self._value: Optional[float] = None
    
    def render(self) -> None:
        if self.default_value is not None:
            self._value = input_float_with_default(
                self.prompt,
                default_value=self.default_value,
                min_value=self.min_value,
                max_value=self.max_value,
                allow_empty=self.allow_empty,
                max_retries=self.max_retries
            )
        else:
            self._value = input_float(
                self.prompt,
                min_value=self.min_value,
                max_value=self.max_value,
                allow_empty=self.allow_empty,
                max_retries=self.max_retries
            )
    
    def get_value(self) -> Optional[float]:
        return self._value


class ConfirmDialog(UIComponent):
    def __init__(self,
                 message: str,
                 default_value: bool = False,
                 danger: bool = False):
        self.message = message
        self.default_value = default_value
        self.danger = danger
        self._value: bool = False
    
    def render(self) -> None:
        if self.danger:
            print("\n" + "!" * 50)
            print(f"[危险操作] {self.message}")
            print("!" * 50)
        
        self._value = input_yes_no(
            self.message,
            default_value=self.default_value
        )
    
    def get_value(self) -> bool:
        return self._value


class MenuRenderer:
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
    
    def render_menu(self, 
                    grouped_items: Dict[str, List[Dict[str, Any]]],
                    context: Dict[str, Any]) -> None:
        self.render_header(context)
        
        for group_name, items in grouped_items.items():
            if items:
                self.render_menu_group(group_name, items)
        
        print("0. 退出系统")
        print("=" * 60)


class TableRenderer:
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
    
    def render(self, rows: List[Dict[str, Any]], title: str = "") -> None:
        if title:
            print(f"\n--- {title} ---")
        
        if not rows:
            print("暂无数据")
            return
        
        headers = [col.get("label", col["key"]) for col in self.columns]
        widths = [col.get("width", 15) for col in self.columns]
        
        format_str = "".join(f"{{:<{w}}}" for w in widths)
        separator = "-" * sum(widths)
        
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
    def __init__(self, show_age: bool = True, show_score: bool = True):
        columns = [
            {"key": "student_id", "label": "学号", "width": 18},
            {"key": "name", "label": "姓名", "width": 16},
            {"key": "age", "label": "年龄", "width": 10, "hide_value": not show_age},
            {"key": "score", "label": "成绩", "width": 10, "hide_value": not show_score},
        ]
        super().__init__(columns)


class RecycledTableRenderer(TableRenderer):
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
