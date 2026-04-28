import sys
import os
from typing import Optional, List, Dict, Any

from models import Student
from storage import JSONStorage, CSVStorage, SQLiteStorage, BaseStorage
from system import AdvancedStudentSystem
from utils import (
    safe_input, safe_input_with_default,
    input_int, input_int_with_default,
    input_float, input_float_with_default,
    input_choice, input_password,
    is_valid_student_id, is_valid_name
)
from config import (
    AppConfig, build_config, save_config, print_config_help
)
from auth import Authenticator
from rbac import (
    Permission, PermissionManager, Role, User, SYSTEM_ROLES
)
from auditor import AuditLogger, AuditLogEntry, OperationType, OPERATION_DISPLAY
from recycle import RecycleBin, RecycledItem
from dataio import ImportMode, ImportResult, ExportResult


def print_menu(config: AppConfig, system: AdvancedStudentSystem):
    print("\n" + "="*60)
    print(f"           {config.app_name} v{config.version}")
    print("="*60)
    
    user = system.get_current_user()
    role = system.get_current_role()
    
    if user and role:
        print(f"当前用户: {user.get_display_name()} ({role.display_name})")
    
    print(f"当前存储: {config.storage.storage_type.upper()}")
    print(f"存储路径: {config.storage.get_storage_path()}")
    
    recycle_bin = system.get_recycle_bin()
    recycle_count = recycle_bin.get_count()
    if recycle_count > 0:
        print(f"回收站: {recycle_count} 条记录")
    
    print("="*60)
    print("--- 学生管理 ---")
    print("1. 添加学生")
    print("2. 删除学生（移到回收站）")
    print("3. 修改学生信息")
    print("4. 查询学生信息")
    print("5. 显示所有学生")
    print("6. 排序学生")
    print("7. 统计信息")
    
    print("\n--- 数据管理 ---")
    print("8. 切换数据存储方式")
    print("9. 保存当前配置")
    print("10. 导入数据 (JSON/CSV)")
    print("11. 导出数据 (JSON/CSV)")
    
    print("\n--- 回收站 ---")
    print("12. 查看回收站")
    print("13. 从回收站恢复")
    print("14. 清空回收站")
    
    print("\n--- 审计日志 ---")
    print("15. 查看操作日志")
    
    print("\n0. 退出系统")
    print("="*60)


def print_students(students: List[Student], system: Optional[AdvancedStudentSystem] = None):
    if not students:
        print("\n没有找到学生信息")
        return
    
    if system:
        pm = system.get_permission_manager()
        can_view_score = pm.has_permission(Permission.VIEW_STUDENT_SCORE)
        can_view_age = pm.has_permission(Permission.VIEW_STUDENT_AGE)
    else:
        can_view_score = True
        can_view_age = True
    
    print("\n" + "-"*75)
    
    header = f"{'学号':<15}{'姓名':<15}"
    if can_view_age:
        header += f"{'年龄':<10}"
    if can_view_score:
        header += f"{'成绩':<10}"
    print(header)
    print("-"*75)
    
    for s in students:
        row = f"{s.student_id:<15}{s.name:<15}"
        if can_view_age:
            row += f"{s.age:<10}"
        else:
            row += f"{'***':<10}"
        if can_view_score:
            row += f"{s.score:<10}"
        else:
            row += f"{'***':<10}"
        print(row)
    
    print("-"*75)


def add_student_ui(system: AdvancedStudentSystem):
    print("\n--- 添加学生 ---")
    
    student_id = safe_input(
        prompt="请输入学号: ",
        validator=is_valid_student_id,
        error_msg="学号不能为空",
        allow_empty=False,
        max_attempts=3
    )
    if student_id is None:
        print("操作已取消")
        return
    
    name = safe_input(
        prompt="请输入姓名: ",
        validator=is_valid_name,
        error_msg="姓名不能为空",
        allow_empty=False,
        max_attempts=3
    )
    if name is None:
        print("操作已取消")
        return
    
    age = input_int(
        prompt="请输入年龄 (1-120): ",
        min_val=1,
        max_val=120,
        allow_empty=False,
        max_attempts=3
    )
    if age is None:
        print("操作已取消")
        return
    
    score = input_float(
        prompt="请输入成绩 (0-100): ",
        min_val=0.0,
        max_val=100.0,
        allow_empty=False,
        max_attempts=3
    )
    if score is None:
        print("操作已取消")
        return
    
    try:
        if system.add_student(student_id, name, age, score):
            print("成功：学生添加成功")
        else:
            print("失败：学生添加失败")
    except Exception as e:
        print(f"添加学生时发生未知错误: {e}")


def remove_student_ui(system: AdvancedStudentSystem):
    print("\n--- 删除学生 ---")
    
    student_id = safe_input(
        prompt="请输入要删除的学生学号: ",
        validator=lambda x: len(x.strip()) > 0,
        error_msg="学号不能为空",
        allow_empty=False,
        max_attempts=3
    )
    if student_id is None:
        print("操作已取消")
        return
    
    student = system.get_student_by_id(student_id)
    if not student:
        print(f"错误：学号 {student_id} 不存在")
        return
    
    print(f"\n即将删除的学生信息：")
    print_students([student], system)
    
    reason = safe_input(
        prompt="删除原因（可选，直接回车跳过）: ",
        allow_empty=True,
        max_attempts=3
    )
    
    confirm = input_choice(
        prompt="确定要删除该学生吗？(y/n): ",
        valid_choices=['y', 'n', 'Y', 'N'],
        max_attempts=3
    )
    
    if confirm is None or confirm.lower() != 'y':
        print("操作已取消")
        return
    
    try:
        if system.remove_student(student_id, reason or ""):
            print("成功：学生已移到回收站")
        else:
            print("失败：学生删除失败")
    except Exception as e:
        print(f"删除学生时发生未知错误: {e}")


def update_student_ui(system: AdvancedStudentSystem):
    print("\n--- 修改学生信息 ---")
    
    student_id = safe_input(
        prompt="请输入要修改的学生学号: ",
        validator=lambda x: len(x.strip()) > 0,
        error_msg="学号不能为空",
        allow_empty=False,
        max_attempts=3
    )
    if student_id is None:
        print("操作已取消")
        return
    
    student = system.get_student_by_id(student_id)
    if not student:
        print(f"错误：学号 {student_id} 不存在")
        return
    
    print("\n当前学生信息：")
    print_students([student], system)
    print("\n（直接回车或输入空值保持原值，方括号内为当前值）")
    
    pm = system.get_permission_manager()
    
    new_name = None
    if pm.has_permission(Permission.EDIT_STUDENT_NAME):
        new_name = safe_input_with_default(
            prompt="请输入新姓名",
            default_value=student.name,
            validator=lambda x: len(x.strip()) > 0 if x else True,
            error_msg="姓名不能为空",
            max_attempts=3
        )
        if new_name is None:
            print("操作已取消")
            return
    else:
        print("提示：您没有修改姓名的权限")
    
    new_age = None
    if pm.has_permission(Permission.EDIT_STUDENT_AGE):
        new_age = input_int_with_default(
            prompt="请输入新年龄",
            default_value=student.age,
            min_val=1,
            max_val=120,
            max_attempts=3
        )
        if new_age is None:
            print("操作已取消")
            return
    else:
        print("提示：您没有修改年龄的权限")
    
    new_score = None
    if pm.has_permission(Permission.EDIT_STUDENT_SCORE):
        new_score = input_float_with_default(
            prompt="请输入新成绩",
            default_value=student.score,
            min_val=0.0,
            max_val=100.0,
            max_attempts=3
        )
        if new_score is None:
            print("操作已取消")
            return
    else:
        print("提示：您没有修改成绩的权限")
    
    name_to_update = new_name if (new_name and new_name != student.name) else None
    age_to_update = new_age if (new_age is not None and new_age != student.age) else None
    score_to_update = new_score if (new_score is not None and new_score != student.score) else None
    
    if name_to_update is None and age_to_update is None and score_to_update is None:
        print("提示：没有任何修改")
        return
    
    if system.update_student(student_id, name_to_update, age_to_update, score_to_update):
        print("成功：学生信息修改成功")
    else:
        print("失败：学生信息修改失败")


def query_student_ui(system: AdvancedStudentSystem):
    print("\n--- 查询学生 ---")
    print("1. 按学号查询")
    print("2. 按姓名模糊查询")
    print("3. 按成绩范围查询")
    print("4. 按年龄范围查询")
    
    choice = input_choice(
        prompt="\n请选择查询方式 (1-4): ",
        valid_choices=['1', '2', '3', '4'],
        max_attempts=3
    )
    
    if choice is None:
        print("操作已取消")
        return
    
    if choice == '1':
        student_id = safe_input(
            prompt="请输入学号: ",
            validator=lambda x: len(x.strip()) > 0,
            error_msg="学号不能为空",
            allow_empty=False,
            max_attempts=3
        )
        if student_id is None:
            print("操作已取消")
            return
        
        student = system.get_student_by_id(student_id)
        if student:
            print_students([student], system)
        else:
            print(f"未找到学号为 {student_id} 的学生")
            
    elif choice == '2':
        keyword = safe_input(
            prompt="请输入姓名关键词: ",
            validator=lambda x: len(x.strip()) > 0,
            error_msg="关键词不能为空",
            allow_empty=False,
            max_attempts=3
        )
        if keyword is None:
            print("操作已取消")
            return
        
        students = system.search_by_name(keyword)
        print_students(students, system)
        print(f"共找到 {len(students)} 名学生")
        
    elif choice == '3':
        pm = system.get_permission_manager()
        if not pm.has_permission(Permission.VIEW_STUDENT_SCORE):
            print("错误：您没有查看成绩的权限")
            return
        
        min_score = input_float(
            prompt="请输入最低分 (0-100): ",
            min_val=0.0,
            max_val=100.0,
            allow_empty=False,
            max_attempts=3
        )
        if min_score is None:
            print("操作已取消")
            return
        
        max_score = input_float(
            prompt="请输入最高分 (0-100): ",
            min_val=0.0,
            max_val=100.0,
            allow_empty=False,
            max_attempts=3
        )
        if max_score is None:
            print("操作已取消")
            return
        
        students = system.search_by_score_range(min_score, max_score)
        print_students(students, system)
        print(f"共找到 {len(students)} 名学生")
            
    elif choice == '4':
        pm = system.get_permission_manager()
        if not pm.has_permission(Permission.VIEW_STUDENT_AGE):
            print("错误：您没有查看年龄的权限")
            return
        
        min_age = input_int(
            prompt="请输入最小年龄 (1-120): ",
            min_val=1,
            max_val=120,
            allow_empty=False,
            max_attempts=3
        )
        if min_age is None:
            print("操作已取消")
            return
        
        max_age = input_int(
            prompt="请输入最大年龄 (1-120): ",
            min_val=1,
            max_val=120,
            allow_empty=False,
            max_attempts=3
        )
        if max_age is None:
            print("操作已取消")
            return
        
        students = system.search_by_age_range(min_age, max_age)
        print_students(students, system)
        print(f"共找到 {len(students)} 名学生")


def sort_student_ui(system: AdvancedStudentSystem):
    print("\n--- 排序学生 ---")
    print("1. 按学号排序")
    print("2. 按姓名排序")
    print("3. 按年龄排序")
    print("4. 按成绩排序")
    
    choice = input_choice(
        prompt="\n请选择排序字段 (1-4): ",
        valid_choices=['1', '2', '3', '4'],
        max_attempts=3
    )
    
    if choice is None:
        print("操作已取消")
        return
    
    reverse_choice = input_choice(
        prompt="是否降序排序？(y/n, 默认升序): ",
        valid_choices=['y', 'n', 'Y', 'N', ''],
        max_attempts=3
    )
    
    key_map = {
        '1': 'student_id',
        '2': 'name',
        '3': 'age',
        '4': 'score'
    }
    
    reverse = reverse_choice and reverse_choice.lower() == 'y'
    students = system.sort_students(key_map[choice], reverse)
    print_students(students, system)


def show_statistics_ui(system: AdvancedStudentSystem):
    print("\n--- 统计信息 ---")
    
    try:
        stats = system.get_statistics()
    except Exception as e:
        print(f"获取统计信息时发生错误: {e}")
        return
    
    if stats['total'] == 0:
        print("暂无学生数据，无法统计")
        return
    
    pm = system.get_permission_manager()
    
    print(f"学生总数: {stats['total']} 人")
    
    if pm.has_permission(Permission.VIEW_STUDENT_SCORE):
        print(f"平均成绩: {stats['average_score']} 分")
        print(f"及格率: {stats['pass_rate']}%")
        print(f"最高分: {stats['max_score']} 分")
        print(f"最低分: {stats['min_score']} 分")
    else:
        print("提示：您没有查看成绩的权限，部分统计信息不可见")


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


def switch_storage_ui(config: AppConfig, system: AdvancedStudentSystem) -> tuple[AppConfig, AdvancedStudentSystem]:
    print("\n--- 切换数据存储方式 ---")
    print("当前可用存储方式：")
    print("1. JSON 文件")
    print("2. CSV 文件")
    print("3. SQLite 数据库")
    
    choice = input_choice(
        prompt="\n请选择存储方式 (1-3): ",
        valid_choices=['1', '2', '3'],
        max_attempts=3
    )
    
    if choice is None:
        print("操作已取消，保持当前存储方式")
        return config, system
    
    storage_type_map = {
        '1': ('json', 'JSON 文件'),
        '2': ('csv', 'CSV 文件'),
        '3': ('sqlite', 'SQLite 数据库')
    }
    
    storage_type, storage_name = storage_type_map[choice]
    
    print(f"\n切换到 {storage_name}...")
    
    config.storage.storage_type = storage_type
    
    try:
        storage = create_storage(config)
        
        pm = system.get_permission_manager()
        audit_logger = system.get_audit_logger()
        recycle_bin = system.get_recycle_bin()
        
        new_system = AdvancedStudentSystem(
            storage=storage,
            permission_manager=pm,
            audit_logger=audit_logger,
            recycle_bin=recycle_bin
        )
        
        print(f"成功切换到 {storage_name}")
        print(f"存储路径: {config.storage.get_storage_path()}")
        print(f"已加载 {new_system.get_student_count()} 条数据")
        return config, new_system
    except Exception as e:
        print(f"切换存储方式失败: {e}")
        print("保持当前存储方式")
        return config, system


def save_config_ui(config: AppConfig):
    print("\n--- 保存配置 ---")
    
    print("当前配置：")
    print(f"  存储类型: {config.storage.storage_type}")
    print(f"  JSON 路径: {config.storage.json_path}")
    print(f"  CSV 路径: {config.storage.csv_path}")
    print(f"  SQLite 路径: {config.storage.sqlite_path}")
    print(f"  自动备份: {'启用' if config.storage.backup_enabled else '禁用'}")
    print(f"  用户认证: {'启用' if config.auth.enabled else '禁用'}")
    
    confirm = input_choice(
        prompt="\n确定要保存配置到 config.json 吗？(y/n): ",
        valid_choices=['y', 'n', 'Y', 'N'],
        max_attempts=3
    )
    
    if confirm and confirm.lower() == 'y':
        if save_config(config):
            print("成功：配置已保存到 config.json")
        else:
            print("失败：保存配置失败")
    else:
        print("操作已取消")


def import_data_ui(system: AdvancedStudentSystem):
    print("\n--- 导入数据 ---")
    
    pm = system.get_permission_manager()
    if not pm.has_permission(Permission.IMPORT_DATA):
        print("错误：您没有导入数据的权限")
        return
    
    file_path = safe_input(
        prompt="请输入导入文件路径 (JSON 或 CSV): ",
        validator=lambda x: len(x.strip()) > 0,
        error_msg="文件路径不能为空",
        allow_empty=False,
        max_attempts=3
    )
    if file_path is None:
        print("操作已取消")
        return
    
    if not os.path.exists(file_path):
        print(f"错误：文件不存在: {file_path}")
        return
    
    print("\n导入模式：")
    print("1. 追加模式（忽略重复学号）")
    print("2. 更新模式（更新重复学号）")
    print("3. 覆盖模式（清空现有数据后导入）")
    
    mode_choice = input_choice(
        prompt="\n请选择导入模式 (1-3): ",
        valid_choices=['1', '2', '3'],
        max_attempts=3
    )
    
    mode_map = {
        '1': ImportMode.APPEND,
        '2': ImportMode.UPDATE,
        '3': ImportMode.OVERWRITE
    }
    
    mode = mode_map.get(mode_choice, ImportMode.APPEND)
    
    print(f"\n正在导入数据: {file_path}")
    
    result = system.import_students(file_path, mode)
    
    print("\n" + "-"*50)
    print("导入结果：")
    print(f"  总记录数: {result.total_count}")
    print(f"  成功导入: {result.imported_count}")
    print(f"  跳过记录: {result.skipped_count}")
    print(f"  错误记录: {result.error_count}")
    
    if result.errors:
        print("\n错误详情：")
        for err in result.errors[:10]:
            print(f"  行 {err['row']}: {err['message']")
        if len(result.errors) > 10:
            print(f"  ... 还有 {len(result.errors) - 10} 条错误")
    
    if result.success:
        print("\n成功：数据导入完成")
    else:
        print("\n失败：数据导入失败")


def export_data_ui(system: AdvancedStudentSystem):
    print("\n--- 导出数据 ---")
    
    pm = system.get_permission_manager()
    if not pm.has_permission(Permission.EXPORT_DATA):
        print("错误：您没有导出数据的权限")
        return
    
    file_path = safe_input(
        prompt="请输入导出文件路径 (.json 或 .csv): ",
        validator=lambda x: len(x.strip()) > 0,
        error_msg="文件路径不能为空",
        allow_empty=False,
        max_attempts=3
    )
    if file_path is None:
        print("操作已取消")
        return
    
    students = system.get_all_students()
    if not students:
        print("提示：没有学生数据可导出")
        return
    
    result = system.export_students(file_path, students)
    
    if result.success:
        print(f"成功：已导出 {result.count} 条记录到 {result.file_path}")
    else:
        print(f"失败：{result.message}")


def view_recycle_bin_ui(system: AdvancedStudentSystem):
    print("\n--- 回收站 ---")
    
    pm = system.get_permission_manager()
    if not pm.has_permission(Permission.VIEW_RECYCLE_BIN):
        print("错误：您没有查看回收站的权限")
        return
    
    recycle_bin = system.get_recycle_bin()
    items = recycle_bin.get_all()
    
    if not items:
        print("回收站为空")
        return
    
    print(f"\n共 {len(items)} 条已删除记录：")
    print("\n" + "-"*100)
    print(f"{'回收ID':<25}{'学号':<12}{'姓名':<10}{'删除人':<12}{'删除时间':<20}")
    print("-"*100)
    
    for item in items[:30]:
        deleted_at = item.deleted_at[:19].replace('T', ' ')
        print(f"{item.recycle_id:<25}{item.student_id:<12}{item.student_data.get('name', '?'):<10}"
              f"{item.deleted_by:<12}{deleted_at:<20}")
    
    if len(items) > 30:
        print(f"\n... 还有 {len(items) - 30} 条记录")
    
    print("-"*100)


def restore_from_recycle_ui(system: AdvancedStudentSystem):
    print("\n--- 从回收站恢复 ---")
    
    pm = system.get_permission_manager()
    if not pm.has_permission(Permission.RESTORE_STUDENT):
        print("错误：您没有恢复数据的权限")
        return
    
    recycle_bin = system.get_recycle_bin()
    
    if recycle_bin.is_empty():
        print("回收站为空")
        return
    
    view_recycle_bin_ui(system)
    
    recycle_id = safe_input(
        prompt="\n请输入要恢复的回收ID: ",
        validator=lambda x: len(x.strip()) > 0,
        error_msg="回收ID不能为空",
        allow_empty=False,
        max_attempts=3
    )
    if recycle_id is None:
        print("操作已取消")
        return
    
    item = recycle_bin.get(recycle_id)
    if not item:
        print(f"错误：回收站中不存在 ID 为 {recycle_id} 的记录")
        return
    
    print(f"\n即将恢复的学生信息：")
    print(f"  学号: {item.student_data.get('student_id')}")
    print(f"  姓名: {item.student_data.get('name')}")
    print(f"  年龄: {item.student_data.get('age')}")
    print(f"  成绩: {item.student_data.get('score')}")
    print(f"  删除人: {item.deleted_by}")
    print(f"  删除时间: {item.deleted_at}")
    
    confirm = input_choice(
        prompt="\n确定要恢复该学生吗？(y/n): ",
        valid_choices=['y', 'n', 'Y', 'N'],
        max_attempts=3
    )
    
    if confirm and confirm.lower() == 'y':
        if system.restore_student(recycle_id):
            print("成功：学生已恢复")
        else:
            print("失败：恢复失败")
    else:
        print("操作已取消")


def purge_recycle_bin_ui(system: AdvancedStudentSystem):
    print("\n--- 清空回收站 ---")
    
    pm = system.get_permission_manager()
    if not pm.has_permission(Permission.PURGE_RECYCLE_BIN):
        print("错误：您没有清空回收站的权限")
        return
    
    recycle_bin = system.get_recycle_bin()
    count = recycle_bin.get_count()
    
    if count == 0:
        print("回收站为空")
        return
    
    print(f"警告：回收站中有 {count} 条记录")
    print("清空后数据将永久删除，无法恢复！")
    
    confirm = input_choice(
        prompt="\n确定要清空回收站吗？(y/n): ",
        valid_choices=['y', 'n', 'Y', 'N'],
        max_attempts=3
    )
    
    if confirm and confirm.lower() == 'y':
        operator, operator_role = "", ""
        user = system.get_current_user()
        role = system.get_current_role()
        if user:
            operator = user.get_display_name()
        if role:
            operator_role = role.name
        
        purged_count = recycle_bin.purge_all()
        
        audit_logger = system.get_audit_logger()
        audit_logger.log_purge(operator, operator_role, purged_count)
        
        print(f"成功：已永久删除 {purged_count} 条记录")
    else:
        print("操作已取消")


def view_audit_log_ui(system: AdvancedStudentSystem):
    print("\n--- 操作日志 ---")
    
    pm = system.get_permission_manager()
    if not pm.has_permission(Permission.VIEW_AUDIT_LOG):
        print("错误：您没有查看审计日志的权限")
        return
    
    audit_logger = system.get_audit_logger()
    
    print("\n查询选项：")
    print("1. 查看最近50条日志")
    print("2. 按操作类型筛选")
    print("3. 按操作人筛选")
    
    choice = input_choice(
        prompt="\n请选择查询方式 (1-3): ",
        valid_choices=['1', '2', '3'],
        max_attempts=3
    )
    
    logs = []
    if choice == '1':
        logs = audit_logger.get_logs(limit=50)
    elif choice == '2':
        print("\n操作类型：")
        print("1. 添加学生")
        print("2. 修改学生")
        print("3. 删除学生")
        print("4. 恢复学生")
        print("5. 导入数据")
        print("6. 导出数据")
        
        op_choice = input_choice(
            prompt="\n请选择操作类型 (1-6): ",
            valid_choices=['1', '2', '3', '4', '5', '6'],
            max_attempts=3
        )
        
        op_map = {
            '1': OperationType.ADD,
            '2': OperationType.UPDATE,
            '3': OperationType.DELETE,
            '4': OperationType.RESTORE,
            '5': OperationType.IMPORT,
            '6': OperationType.EXPORT
        }
        
        if op_choice in op_map:
            logs = audit_logger.get_logs(operation_type=op_map[op_choice], limit=50)
            
    elif choice == '3':
        operator = safe_input(
            prompt="请输入操作人名称: ",
            validator=lambda x: len(x.strip()) > 0,
            error_msg="操作人不能为空",
            allow_empty=False,
            max_attempts=3
        )
        if operator:
            logs = audit_logger.get_logs(operator=operator, limit=50)
    
    if not logs:
        print("\n没有找到日志记录")
        return
    
    print(f"\n共找到 {len(logs)} 条日志记录：")
    print("\n" + "-"*100)
    print(f"{'时间':<20}{'操作':<12}{'操作人':<12}{'目标':<12}{'详情'}")
    print("-"*100)
    
    for log in logs:
        timestamp = log.timestamp[:19].replace('T', ' ')
        op_display = OPERATION_DISPLAY.get(
            OperationType(log.operation_type) 
            if log.operation_type in [ot.value for ot in OperationType]
            else log.operation_type,
            log.operation_type
        )
        target = log.target_id or "-"
        details = str(log.details)[:40] if log.details else ""
        
        print(f"{timestamp:<20}{op_display:<12}{log.operator:<12}{target:<12}{details}")
    
    print("-"*100)


def main():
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
        system = AdvancedStudentSystem(
            storage=storage,
            permission_manager=permission_manager,
            audit_logger=audit_logger,
            recycle_bin=recycle_bin
        )
        print(f"已加载 {system.get_student_count()} 条学生数据")
    except Exception as e:
        print(f"初始化系统失败: {e}")
        print("请检查数据文件是否损坏")
        sys.exit(1)
    
    while True:
        try:
            print_menu(config, system)
            
            valid_choices = [str(i) for i in range(16)]
            choice = input_choice(
                prompt="\n请输入选项 (0-15): ",
                valid_choices=valid_choices,
                max_attempts=3
            )
            
            if choice is None:
                print("无效的选项，请重新输入")
                continue
            
            if choice == '0':
                if authenticator and authenticator.is_authenticated():
                    authenticator.logout()
                    operator, operator_role = "", ""
                    user = system.get_current_user()
                    role = system.get_current_role()
                    if user:
                        operator = user.get_display_name()
                    if role:
                        operator_role = role.name
                    audit_logger.log_logout(operator, operator_role)
                print("\n感谢使用学生管理系统，再见！")
                sys.exit(0)
                
            elif choice == '1':
                add_student_ui(system)
                
            elif choice == '2':
                remove_student_ui(system)
                
            elif choice == '3':
                update_student_ui(system)
                
            elif choice == '4':
                query_student_ui(system)
                
            elif choice == '5':
                students = system.get_all_students()
                print_students(students, system)
                print(f"共 {len(students)} 名学生")
                
            elif choice == '6':
                sort_student_ui(system)
                
            elif choice == '7':
                show_statistics_ui(system)
                
            elif choice == '8':
                config, system = switch_storage_ui(config, system)
                
            elif choice == '9':
                save_config_ui(config)
                
            elif choice == '10':
                import_data_ui(system)
                
            elif choice == '11':
                export_data_ui(system)
                
            elif choice == '12':
                view_recycle_bin_ui(system)
                
            elif choice == '13':
                restore_from_recycle_ui(system)
                
            elif choice == '14':
                purge_recycle_bin_ui(system)
                
            elif choice == '15':
                view_audit_log_ui(system)
                
        except KeyboardInterrupt:
            print("\n\n程序被用户中断")
            confirm = input_choice(
                prompt="确定要退出吗？(y/n): ",
                valid_choices=['y', 'n', 'Y', 'N'],
                max_attempts=3
            )
            if confirm and confirm.lower() == 'y':
                if authenticator and authenticator.is_authenticated():
                    authenticator.logout()
                print("\n感谢使用学生管理系统，再见！")
                sys.exit(0)
        except EOFError:
            print("\n\n输入流被关闭，程序退出")
            sys.exit(1)
        except Exception as e:
            print(f"\n发生未预期的错误: {e}")
            import traceback
            traceback.print_exc()
            print("系统将继续运行，请重试操作")


if __name__ == "__main__":
    if "--help" in sys.argv or "-h" in sys.argv:
        print_config_help()
        sys.exit(0)
    
    main()
