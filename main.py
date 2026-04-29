import sys
import os
from typing import Optional

from config import AppConfig, build_config, save_config, print_config_help
from auth import Authenticator
from rbac import PermissionManager, User, SYSTEM_ROLES
from storage import JSONStorage, CSVStorage, SQLiteStorage, BaseStorage
from auditor import AuditLogger, OperationType
from recycle import RecycleBin

from services import StudentService
from ui import StudentController


def create_storage(config: AppConfig) -> BaseStorage:
    storage_type = config.storage.storage_type
    backup_enabled = config.storage.backup_enabled
    
    if storage_type == "json":
        return JSONStorage(config.storage.json_path, backup_enabled)
    elif storage_type == "csv":
        return CSVStorage(config.storage.csv_path, backup_enabled)
    elif storage_type == "sqlite":
        return SQLiteStorage(config.storage.sqlite_path, backup_enabled)
    else:
        return JSONStorage(config.storage.json_path, backup_enabled)


def init_application() -> tuple[AppConfig, StudentController]:
    config = build_config()
    
    print(f"\n欢迎使用 {config.app_name} v{config.version}！")
    print(f"存储类型: {config.storage.storage_type.upper()}")
    print(f"存储路径: {config.storage.get_storage_path()}")
    
    permission_manager = PermissionManager()
    audit_logger = AuditLogger()
    recycle_bin = RecycleBin()
    
    authenticator: Optional[Authenticator] = None
    
    if config.auth.enabled:
        authenticator = Authenticator(
            username=config.auth.username,
            password=config.auth.password,
            max_attempts=config.auth.max_login_attempts
        )
        
        if not authenticator.login():
            print("\n登录失败，程序退出")
            sys.exit(1)
        
        permission_manager.create_user(
            username=config.auth.username,
            role_name="admin",
            display_name=config.auth.username,
            password_hash=authenticator._hash_password(config.auth.password)
        )
        user = permission_manager.get_user(config.auth.username)
        permission_manager.set_current_user(user)
        
        operator = config.auth.username
        operator_role = "admin"
        audit_logger.log_login(operator, operator_role, True)
    else:
        permission_manager.create_user(
            username="guest",
            role_name="admin",
            display_name="Guest User"
        )
        user = permission_manager.get_user("guest")
        permission_manager.set_current_user(user)
    
    try:
        storage = create_storage(config)
        service = StudentService(
            storage=storage,
            permission_manager=permission_manager,
            audit_logger=audit_logger,
            recycle_bin=recycle_bin
        )
        
        student_count = service.get_student_count()
        print(f"已加载 {student_count} 条学生数据")
        
        controller = StudentController(service=service)
        
        return config, controller
        
    except Exception as e:
        print(f"初始化系统失败: {e}")
        import traceback
        traceback.print_exc()
        print("请检查数据文件是否损坏")
        sys.exit(1)


def main():
    config, controller = init_application()
    
    try:
        controller.run()
    except KeyboardInterrupt:
        print("\n\n程序被用户中断")
        print("感谢使用学生管理系统，再见！")
        sys.exit(0)
    except Exception as e:
        print(f"\n发生未预期的错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    if "--help" in sys.argv or "-h" in sys.argv:
        print_config_help()
        sys.exit(0)
    
    main()
