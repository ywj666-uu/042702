import hashlib
import os
from typing import Optional, Dict, Any
from dataclasses import dataclass


@dataclass
class User:
    username: str
    password_hash: str
    role: str = "admin"


class Authenticator:
    def __init__(self, username: str = "admin", password: str = "admin123",
                 max_attempts: int = 3):
        self._users: Dict[str, User] = {}
        self._max_attempts = max_attempts
        self._failed_attempts: Dict[str, int] = {}
        self._current_user: Optional[User] = None
        
        self.add_user(username, password)
    
    @staticmethod
    def _hash_password(password: str) -> str:
        password_bytes = password.encode('utf-8')
        hash_obj = hashlib.sha256(password_bytes)
        return hash_obj.hexdigest()
    
    def add_user(self, username: str, password: str, role: str = "admin") -> bool:
        if not username or not username.strip():
            return False
        if not password or len(password) < 1:
            return False
        
        username = username.strip()
        password_hash = self._hash_password(password)
        self._users[username] = User(username, password_hash, role)
        return True
    
    def verify_credentials(self, username: str, password: str) -> bool:
        if not username or not password:
            return False
        
        username = username.strip()
        
        if username in self._failed_attempts:
            if self._failed_attempts[username] >= self._max_attempts:
                print(f"错误：用户 '{username}' 已被锁定，请稍后再试")
                return False
        
        if username not in self._users:
            self._record_failed_attempt(username)
            print("错误：用户名或密码错误")
            return False
        
        user = self._users[username]
        password_hash = self._hash_password(password)
        
        if password_hash == user.password_hash:
            self._reset_failed_attempts(username)
            self._current_user = user
            return True
        else:
            self._record_failed_attempt(username)
            print("错误：用户名或密码错误")
            return False
    
    def _record_failed_attempt(self, username: str):
        if username not in self._failed_attempts:
            self._failed_attempts[username] = 0
        
        self._failed_attempts[username] += 1
        
        remaining = self._max_attempts - self._failed_attempts[username]
        if remaining > 0:
            print(f"提示：剩余尝试次数: {remaining}")
        else:
            print(f"错误：已达到最大尝试次数({self._max_attempts})，用户被临时锁定")
    
    def _reset_failed_attempts(self, username: str):
        if username in self._failed_attempts:
            del self._failed_attempts[username]
    
    def login(self) -> bool:
        print("\n=== 管理员登录 ===")
        print(f"（最多 {self._max_attempts} 次尝试机会）")
        
        attempts = 0
        while self._max_attempts is None or attempts < self._max_attempts:
            try:
                from utils import input_password, safe_input
                
                username = safe_input(
                    prompt="请输入用户名: ",
                    validator=lambda x: len(x.strip()) > 0,
                    error_msg="用户名不能为空",
                    allow_empty=False,
                    max_attempts=3
                )
                
                if username is None:
                    print("登录已取消")
                    return False
                
                password = input_password(
                    prompt="请输入密码: ",
                    min_length=1,
                    max_attempts=3
                )
                
                if password is None:
                    print("登录已取消")
                    return False
                
                if self.verify_credentials(username, password):
                    print(f"\n登录成功！欢迎, {username}")
                    return True
                
                attempts += 1
                
            except (KeyboardInterrupt, EOFError):
                print("\n\n登录已取消")
                return False
        
        print("\n错误：登录尝试次数过多，程序退出")
        return False
    
    def logout(self) -> bool:
        if self._current_user:
            print(f"\n用户 {self._current_user.username} 已登出")
            self._current_user = None
            return True
        return False
    
    def get_current_user(self) -> Optional[User]:
        return self._current_user
    
    def is_authenticated(self) -> bool:
        return self._current_user is not None
