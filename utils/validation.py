from typing import Optional, TypeVar, Callable, Any

T = TypeVar('T')


def safe_input(prompt: str, 
               validator: Optional[Callable[[str], bool]] = None,
               error_msg: str = "输入无效，请重新输入",
               allow_empty: bool = False,
               max_attempts: int = 3) -> Optional[str]:
    """
    安全获取用户输入，支持验证和重试机制
    
    Args:
        prompt: 提示信息
        validator: 验证函数，返回True表示有效
        error_msg: 验证失败时的错误消息
        allow_empty: 是否允许空输入
        max_attempts: 最大重试次数，为None则无限重试
    
    Returns:
        验证通过的输入字符串，或None（超过重试次数）
    """
    attempts = 0
    while max_attempts is None or attempts < max_attempts:
        try:
            user_input = input(prompt).strip()
            
            if not allow_empty and user_input == "":
                print("输入不能为空，请重新输入")
                attempts += 1
                continue
            
            if validator and not validator(user_input):
                print(error_msg)
                attempts += 1
                continue
            
            return user_input
            
        except (EOFError, KeyboardInterrupt):
            print("\n输入被中断")
            return None
        except Exception as e:
            print(f"输入错误: {e}")
            attempts += 1
    
    print(f"已超过最大重试次数({max_attempts})")
    return None


def safe_input_with_default(prompt: str,
                             default_value: Any,
                             validator: Optional[Callable[[str], bool]] = None,
                             error_msg: str = "输入无效，请重新输入",
                             max_attempts: int = 3) -> Any:
    """
    带默认值的安全输入，空输入使用默认值
    
    Args:
        prompt: 提示信息
        default_value: 默认值（空输入时返回）
        validator: 验证函数
        error_msg: 错误消息
        max_attempts: 最大重试次数
    
    Returns:
        输入值或默认值
    """
    default_str = str(default_value) if default_value is not None else ""
    full_prompt = f"{prompt} [{default_str}]: "
    
    def combined_validator(v: str) -> bool:
        if v == "":
            return True
        if validator:
            return validator(v)
        return True
    
    result = safe_input(
        prompt=full_prompt,
        validator=combined_validator,
        error_msg=error_msg,
        allow_empty=True,
        max_attempts=max_attempts
    )
    
    if result is None:
        return None
    if result == "":
        return default_value
    return result


def parse_int(value: str, min_val: Optional[int] = None, 
              max_val: Optional[int] = None) -> Optional[int]:
    """
    安全解析整数，支持范围验证
    
    Args:
        value: 输入字符串
        min_val: 最小值（包含）
        max_val: 最大值（包含）
    
    Returns:
        解析后的整数，或None（解析失败或超出范围）
    """
    try:
        result = int(value)
        
        if min_val is not None and result < min_val:
            return None
        if max_val is not None and result > max_val:
            return None
        
        return result
    except (ValueError, TypeError):
        return None


def parse_float(value: str, min_val: Optional[float] = None,
                max_val: Optional[float] = None) -> Optional[float]:
    """
    安全解析浮点数，支持范围验证
    
    Args:
        value: 输入字符串
        min_val: 最小值（包含）
        max_val: 最大值（包含）
    
    Returns:
        解析后的浮点数，或None（解析失败或超出范围）
    """
    try:
        result = float(value)
        
        if min_val is not None and result < min_val:
            return None
        if max_val is not None and result > max_val:
            return None
        
        return result
    except (ValueError, TypeError):
        return None


def input_int(prompt: str, min_val: Optional[int] = None,
              max_val: Optional[int] = None, allow_empty: bool = False,
              max_attempts: int = 3) -> Optional[int]:
    """
    获取整数输入，内置验证和重试
    
    Args:
        prompt: 提示信息
        min_val: 最小值
        max_val: 最大值
        allow_empty: 是否允许空输入（返回None）
        max_attempts: 最大重试次数
    
    Returns:
        整数或None
    """
    def validator(v: str) -> bool:
        if allow_empty and v == "":
            return True
        result = parse_int(v, min_val, max_val)
        return result is not None
    
    range_msg = ""
    if min_val is not None and max_val is not None:
        range_msg = f"（{min_val}-{max_val}）"
    elif min_val is not None:
        range_msg = f"（≥{min_val}）"
    elif max_val is not None:
        range_msg = f"（≤{max_val}）"
    
    error_msg = f"请输入有效的整数{range_msg}"
    
    result = safe_input(
        prompt=prompt,
        validator=validator,
        error_msg=error_msg,
        allow_empty=allow_empty,
        max_attempts=max_attempts
    )
    
    if result is None:
        return None
    if result == "" and allow_empty:
        return None
    
    return parse_int(result, min_val, max_val)


def input_int_with_default(prompt: str, default_value: int,
                           min_val: Optional[int] = None,
                           max_val: Optional[int] = None,
                           max_attempts: int = 3) -> Optional[int]:
    """
    带默认值的整数输入，空输入使用默认值
    
    Args:
        prompt: 提示信息
        default_value: 默认值
        min_val: 最小值
        max_val: 最大值
        max_attempts: 最大重试次数
    
    Returns:
        整数或None
    """
    def validator(v: str) -> bool:
        if v == "":
            return True
        result = parse_int(v, min_val, max_val)
        return result is not None
    
    range_msg = ""
    if min_val is not None and max_val is not None:
        range_msg = f"（{min_val}-{max_val}）"
    
    result = safe_input_with_default(
        prompt=prompt + (f" {range_msg}" if range_msg else ""),
        default_value=default_value,
        validator=validator,
        error_msg=f"请输入有效的整数{range_msg}",
        max_attempts=max_attempts
    )
    
    if result is None:
        return None
    if isinstance(result, int):
        return result
    
    return parse_int(result, min_val, max_val)


def input_float(prompt: str, min_val: Optional[float] = None,
                max_val: Optional[float] = None, allow_empty: bool = False,
                max_attempts: int = 3) -> Optional[float]:
    """
    获取浮点数输入，内置验证和重试
    
    Args:
        prompt: 提示信息
        min_val: 最小值
        max_val: 最大值
        allow_empty: 是否允许空输入（返回None）
        max_attempts: 最大重试次数
    
    Returns:
        浮点数或None
    """
    def validator(v: str) -> bool:
        if allow_empty and v == "":
            return True
        result = parse_float(v, min_val, max_val)
        return result is not None
    
    range_msg = ""
    if min_val is not None and max_val is not None:
        range_msg = f"（{min_val}-{max_val}）"
    elif min_val is not None:
        range_msg = f"（≥{min_val}）"
    elif max_val is not None:
        range_msg = f"（≤{max_val}）"
    
    error_msg = f"请输入有效的数字{range_msg}"
    
    result = safe_input(
        prompt=prompt,
        validator=validator,
        error_msg=error_msg,
        allow_empty=allow_empty,
        max_attempts=max_attempts
    )
    
    if result is None:
        return None
    if result == "" and allow_empty:
        return None
    
    return parse_float(result, min_val, max_val)


def input_float_with_default(prompt: str, default_value: float,
                             min_val: Optional[float] = None,
                             max_val: Optional[float] = None,
                             max_attempts: int = 3) -> Optional[float]:
    """
    带默认值的浮点数输入，空输入使用默认值
    
    Args:
        prompt: 提示信息
        default_value: 默认值
        min_val: 最小值
        max_val: 最大值
        max_attempts: 最大重试次数
    
    Returns:
        浮点数或None
    """
    def validator(v: str) -> bool:
        if v == "":
            return True
        result = parse_float(v, min_val, max_val)
        return result is not None
    
    range_msg = ""
    if min_val is not None and max_val is not None:
        range_msg = f"（{min_val}-{max_val}）"
    
    result = safe_input_with_default(
        prompt=prompt + (f" {range_msg}" if range_msg else ""),
        default_value=default_value,
        validator=validator,
        error_msg=f"请输入有效的数字{range_msg}",
        max_attempts=max_attempts
    )
    
    if result is None:
        return None
    if isinstance(result, (int, float)):
        return float(result)
    
    return parse_float(result, min_val, max_val)


def input_choice(prompt: str, valid_choices: list, 
                 max_attempts: int = 3) -> Optional[Any]:
    """
    从有效选项中选择输入
    
    Args:
        prompt: 提示信息
        valid_choices: 有效选项列表
        max_attempts: 最大重试次数
    
    Returns:
        选择的选项，或None
    """
    choices_str = "/".join(str(c) for c in valid_choices)
    
    def validator(v: str) -> bool:
        return v in valid_choices or str(v) in [str(c) for c in valid_choices]
    
    error_msg = f"请选择有效选项: {choices_str}"
    
    result = safe_input(
        prompt=prompt,
        validator=validator,
        error_msg=error_msg,
        allow_empty=False,
        max_attempts=max_attempts
    )
    
    if result is None:
        return None
    
    for choice in valid_choices:
        if str(result) == str(choice):
            return choice
    
    return None


def input_password(prompt: str = "请输入密码: ",
                   min_length: int = 1,
                   max_attempts: int = 3) -> Optional[str]:
    """
    安全输入密码（隐藏输入）
    
    Args:
        prompt: 提示信息
        min_length: 最小长度
        max_attempts: 最大重试次数
    
    Returns:
        密码字符串或None
    """
    import getpass
    
    attempts = 0
    while max_attempts is None or attempts < max_attempts:
        try:
            password = getpass.getpass(prompt=prompt)
            
            if len(password) < min_length:
                print(f"密码长度至少为 {min_length} 个字符")
                attempts += 1
                continue
            
            return password
            
        except (EOFError, KeyboardInterrupt):
            print("\n输入被中断")
            return None
        except Exception as e:
            print(f"输入错误: {e}")
            attempts += 1
    
    print(f"已超过最大重试次数({max_attempts})")
    return None


def is_valid_student_id(student_id: str) -> bool:
    """验证学号是否有效（非空字符串）"""
    return student_id is not None and len(student_id.strip()) > 0


def is_valid_name(name: str) -> bool:
    """验证姓名是否有效（非空字符串）"""
    return name is not None and len(name.strip()) > 0


def is_valid_age(age: int) -> bool:
    """验证年龄是否有效（> 0）"""
    return age is not None and age > 0


def is_valid_score(score: float) -> bool:
    """验证成绩是否有效（0-100）"""
    return score is not None and 0 <= score <= 100


def input_yes_no(prompt: str, default_value: bool = False) -> bool:
    """
    确认输入（是/否）
    
    Args:
        prompt: 提示信息
        default_value: 默认值（True为是，False为否）
    
    Returns:
        True（是）或 False（否）
    """
    default_str = "y" if default_value else "n"
    full_prompt = f"{prompt} (y/n, 默认[{default_str}]): "
    
    valid_choices = ['y', 'n', 'Y', 'N', '']
    
    def validator(v: str) -> bool:
        return v in valid_choices
    
    result = safe_input(
        prompt=full_prompt,
        validator=validator,
        error_msg="请输入 y 或 n",
        allow_empty=True,
        max_attempts=3
    )
    
    if result is None:
        return False
    
    if result == "":
        return default_value
    
    return result.lower() == 'y'
