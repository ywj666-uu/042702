import os
import json
import argparse
from typing import Optional, Dict, Any
from dataclasses import dataclass, field


@dataclass
class StorageConfig:
    storage_type: str = "json"
    json_path: str = "students.json"
    csv_path: str = "students.csv"
    sqlite_path: str = "students.db"
    backup_enabled: bool = True
    
    def get_storage_path(self) -> str:
        if self.storage_type == "json":
            return self.json_path
        elif self.storage_type == "csv":
            return self.csv_path
        elif self.storage_type == "sqlite":
            return self.sqlite_path
        return self.json_path


@dataclass
class AuthConfig:
    enabled: bool = False
    username: str = "admin"
    password: str = "admin123"
    max_login_attempts: int = 3


@dataclass
class AppConfig:
    storage: StorageConfig = field(default_factory=StorageConfig)
    auth: AuthConfig = field(default_factory=AuthConfig)
    app_name: str = "学生管理系统"
    version: str = "2.0.0"


DEFAULT_CONFIG_FILE = "config.json"


def load_config_from_file(config_path: str) -> Optional[Dict[str, Any]]:
    if not os.path.exists(config_path):
        return None
    
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config_data = json.load(f)
        return config_data
    except json.JSONDecodeError as e:
        print(f"警告：配置文件格式错误: {e}，使用默认配置")
        return None
    except Exception as e:
        print(f"警告：读取配置文件失败: {e}，使用默认配置")
        return None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="学生管理系统")
    
    parser.add_argument(
        "--storage", "-s",
        choices=["json", "csv", "sqlite"],
        help="存储类型: json, csv, sqlite"
    )
    
    parser.add_argument(
        "--json-path",
        help="JSON 存储文件路径"
    )
    
    parser.add_argument(
        "--csv-path",
        help="CSV 存储文件路径"
    )
    
    parser.add_argument(
        "--sqlite-path",
        help="SQLite 数据库文件路径"
    )
    
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="禁用自动备份"
    )
    
    parser.add_argument(
        "--enable-auth",
        action="store_true",
        help="启用用户认证"
    )
    
    parser.add_argument(
        "--username",
        help="管理员用户名"
    )
    
    parser.add_argument(
        "--password",
        help="管理员密码"
    )
    
    parser.add_argument(
        "--config", "-c",
        default=DEFAULT_CONFIG_FILE,
        help="配置文件路径 (默认: config.json)"
    )
    
    return parser.parse_args()


def build_config() -> AppConfig:
    args = parse_args()
    
    config = AppConfig()
    
    file_config = load_config_from_file(args.config)
    if file_config:
        if "storage" in file_config:
            storage_cfg = file_config["storage"]
            if "type" in storage_cfg:
                config.storage.storage_type = storage_cfg["type"]
            if "json_path" in storage_cfg:
                config.storage.json_path = storage_cfg["json_path"]
            if "csv_path" in storage_cfg:
                config.storage.csv_path = storage_cfg["csv_path"]
            if "sqlite_path" in storage_cfg:
                config.storage.sqlite_path = storage_cfg["sqlite_path"]
            if "backup_enabled" in storage_cfg:
                config.storage.backup_enabled = storage_cfg["backup_enabled"]
        
        if "auth" in file_config:
            auth_cfg = file_config["auth"]
            if "enabled" in auth_cfg:
                config.auth.enabled = auth_cfg["enabled"]
            if "username" in auth_cfg:
                config.auth.username = auth_cfg["username"]
            if "password" in auth_cfg:
                config.auth.password = auth_cfg["password"]
            if "max_login_attempts" in auth_cfg:
                config.auth.max_login_attempts = auth_cfg["max_login_attempts"]
    
    if args.storage:
        config.storage.storage_type = args.storage
    
    if args.json_path:
        config.storage.json_path = args.json_path
    
    if args.csv_path:
        config.storage.csv_path = args.csv_path
    
    if args.sqlite_path:
        config.storage.sqlite_path = args.sqlite_path
    
    if args.no_backup:
        config.storage.backup_enabled = False
    
    if args.enable_auth:
        config.auth.enabled = True
    
    if args.username:
        config.auth.username = args.username
    
    if args.password:
        config.auth.password = args.password
    
    return config


def save_config(config: AppConfig, config_path: str = DEFAULT_CONFIG_FILE) -> bool:
    try:
        config_data = {
            "storage": {
                "type": config.storage.storage_type,
                "json_path": config.storage.json_path,
                "csv_path": config.storage.csv_path,
                "sqlite_path": config.storage.sqlite_path,
                "backup_enabled": config.storage.backup_enabled
            },
            "auth": {
                "enabled": config.auth.enabled,
                "username": config.auth.username,
                "max_login_attempts": config.auth.max_login_attempts
            }
        }
        
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, ensure_ascii=False, indent=4)
        
        return True
    except Exception as e:
        print(f"保存配置文件失败: {e}")
        return False


def print_config_help():
    print("\n=== 配置说明 ===")
    print("\n命令行参数:")
    print("  --storage, -s      存储类型: json, csv, sqlite")
    print("  --json-path        JSON 文件路径")
    print("  --csv-path         CSV 文件路径")
    print("  --sqlite-path      SQLite 数据库路径")
    print("  --no-backup        禁用自动备份")
    print("  --enable-auth      启用用户认证")
    print("  --username         管理员用户名")
    print("  --password         管理员密码")
    print("  --config, -c       配置文件路径 (默认: config.json)")
    
    print("\n配置文件格式 (config.json):")
    print('''
{
    "storage": {
        "type": "json",
        "json_path": "students.json",
        "csv_path": "students.csv",
        "sqlite_path": "students.db",
        "backup_enabled": true
    },
    "auth": {
        "enabled": false,
        "username": "admin",
        "password": "admin123",
        "max_login_attempts": 3
    }
}
''')
    
    print("\n示例:")
    print("  python main.py --storage sqlite --sqlite-path ./data/my.db")
    print("  python main.py --enable-auth --username myuser --password mypass")
    print("  python main.py --config ./my_config.json")
