import sys
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
from collections import OrderedDict

from rbac import (
    PermissionManager,
    Permission,
    User,
    Role,
    SYSTEM_ROLES
)
from dataio import ImportMode
from auditor import OperationType

from core import (
    error_handler,
    error_context,
    get_friendly_message,
    PermissionDeniedError,
    DataNotFoundError,
    DuplicateKeyError,
    ValidationError,
    OperationCancelledError
)
from services import (
    StudentService,
    StudentDTO,
    StatisticsDTO,
    RecycledItemDTO,
    AuditLogDTO
)
from .menu_config import MenuConfig, MenuItem, MenuGroup, menu_config
from .module_loader import ModuleLoader, module_loader
from .components import (
    TextInput,
    IntInput,
    FloatInput,
    ConfirmDialog,
    MenuRenderer,
    StudentTableRenderer,
    RecycledTableRenderer,
    AuditLogTableRenderer,
    print_success,
    print_error,
    print_warning,
    print_info,
    print_divider,
    print_header
)


class MenuIndex:
    def __init__(self):
        self._menu_to_index: Dict[str, int] = {}
        self._index_to_menu: Dict[int, Tuple[str, MenuItem]] = {}
        self._current_index: int = 0
    
    def clear(self) -> None:
        self._menu_to_index.clear()
        self._index_to_menu.clear()
        self._current_index = 0
    
    def add_menu(self, menu: MenuItem) -> int:
        self._current_index += 1
        self._menu_to_index[menu.menu_id] = self._current_index
        self._index_to_menu[self._current_index] = (menu.menu_id, menu)
        return self._current_index
    
    def get_index(self, menu_id: str) -> Optional[int]:
        return self._menu_to_index.get(menu_id)
    
    def get_menu(self, index: int) -> Optional[Tuple[str, MenuItem]]:
        return self._index_to_menu.get(index)
    
    def get_all_indices(self) -> Dict[int, Tuple[str, MenuItem]]:
        return self._index_to_menu.copy()


class StudentController:
    def __init__(self, 
                 service: Optional[StudentService] = None,
                 config: Optional[MenuConfig] = None):
        
        self._service = service if service else StudentService()
        self._menu_config = config if config else menu_config
        self._menu_index = MenuIndex()
        self._menu_renderer = MenuRenderer("学生管理系统", "2.1.0")
        
        self._running: bool = False
    
    @property
    def service(self) -> StudentService:
        return self._service
    
    def _build_menu_context(self) -> Dict[str, Any]:
        context = {}
        
        user = self._service.get_current_user()
        role = self._service.get_current_role()
        
        if user:
            context["current_user"] = user
            context["current_role"] = role
        
        recycle_count = self._service.get_recycle_bin_count()
        context["recycle_count"] = recycle_count
        
        return context
    
    def _check_permission(self, permission_str: str) -> bool:
        permission_map = {
            "ADD_STUDENT": Permission.ADD_STUDENT,
            "DELETE_STUDENT": Permission.DELETE_STUDENT,
            "EDIT_STUDENT_NAME": Permission.EDIT_STUDENT_NAME,
            "VIEW_RECYCLE_BIN": Permission.VIEW_RECYCLE_BIN,
            "RESTORE_STUDENT": Permission.RESTORE_STUDENT,
            "PURGE_RECYCLE_BIN": Permission.PURGE_RECYCLE_BIN,
            "VIEW_AUDIT_LOG": Permission.VIEW_AUDIT_LOG,
            "IMPORT_DATA": Permission.IMPORT_DATA,
            "EXPORT_DATA": Permission.EXPORT_DATA,
        }
        
        pm = self._service.get_permission_manager()
        
        perm = permission_map.get(permission_str)
        if perm:
            return pm.has_permission(perm)
        
        return True
    
    def _rebuild_menu_index(self) -> Dict[str, List[Dict[str, Any]]]:
        self._menu_index.clear()
        
        visible_menus = self._menu_config.get_visible_menus(self._check_permission)
        
        groups: Dict[str, List[Dict[str, Any]]] = OrderedDict()
        for menu in visible_menus:
            if menu.group == MenuGroup.SYSTEM:
                continue
            
            group_name = menu.group.value
            if group_name not in groups:
                groups[group_name] = []
            
            index = self._menu_index.add_menu(menu)
            
            groups[group_name].append({
                "index": index,
                "menu_id": menu.menu_id,
                "label": menu.label,
                "description": menu.description,
                "handler": menu.handler
            })
        
        return groups
    
    def _display_menu(self) -> Dict[int, Tuple[str, MenuItem]]:
        grouped_items = self._rebuild_menu_index()
        context = self._build_menu_context()
        
        self._menu_renderer.render_menu(grouped_items, context)
        
        return self._menu_index.get_all_indices()
    
    def _get_student_table_renderer(self) -> StudentTableRenderer:
        show_age = self._service.can_view_field("age")
        show_score = self._service.can_view_field("score")
        return StudentTableRenderer(show_age=show_age, show_score=show_score)
    
    def _display_students(self, students: List[StudentDTO], title: str = "学生列表") -> None:
        if not students:
            print_info("没有找到匹配的学生")
            return
        
        renderer = self._get_student_table_renderer()
        
        rows = []
        for dto in students:
            row = {
                "student_id": dto.student_id,
                "name": dto.name,
                "age": dto.age if dto.age > 0 else None,
                "score": dto.score if dto.score >= 0 else None
            }
            rows.append(row)
        
        renderer.render(rows, title)
    
    def _display_statistics(self, stats: StatisticsDTO) -> None:
        print_header("统计信息")
        print(f"学生总数: {stats.total}")
        print(f"平均分: {stats.average_score:.1f}")
        print(f"及格率: {stats.pass_rate:.1f}%")
        print(f"最高分: {stats.max_score}")
        print(f"最低分: {stats.min_score}")
        print_divider()
    
    def _display_recycle_bin(self, items: List[RecycledItemDTO]) -> None:
        if not items:
            print_info("回收站为空")
            return
        
        renderer = RecycledTableRenderer()
        
        rows = []
        for item in items:
            student_name = item.student_data.get("name", "N/A") if item.student_data else "N/A"
            
            rows.append({
                "recycle_id": item.recycle_id,
                "student_id": item.student_id,
                "student_name": student_name,
                "deleted_by": item.deleted_by,
                "deleted_at": item.deleted_at
            })
        
        renderer.render(rows, "回收站")
    
    def _display_audit_logs(self, logs: List[AuditLogDTO]) -> None:
        if not logs:
            print_info("没有操作日志")
            return
        
        renderer = AuditLogTableRenderer()
        
        op_type_names = {
            "ADD": "添加学生",
            "UPDATE": "修改学生",
            "DELETE": "删除学生",
            "RESTORE": "恢复学生",
            "IMPORT": "导入数据",
            "EXPORT": "导出数据",
            "LOGIN": "登录",
            "LOGOUT": "登出",
            "PURGE": "清空回收站",
        }
        
        rows = []
        for log in logs:
            op_name = op_type_names.get(log.operation_type, log.operation_type)
            
            details_str = str(log.details)
            if len(details_str) > 28:
                details_str = details_str[:25] + "..."
            
            rows.append({
                "timestamp": log.timestamp.replace("T", " ")[:19],
                "operation_type": op_name,
                "operator": log.operator,
                "target_id": log.target_id or "-",
                "details_short": details_str
            })
        
        renderer.render(rows, "操作日志")
    
    @error_handler()
    def handle_add_student(self) -> None:
        print_header("添加学生")
        
        student_id_input = TextInput(
            prompt="请输入学号",
            allow_empty=False,
            max_retries=3
        )
        student_id_input.render()
        student_id = student_id_input.get_value()
        if not student_id:
            return
        
        name_input = TextInput(
            prompt="请输入姓名",
            allow_empty=False,
            max_retries=3
        )
        name_input.render()
        name = name_input.get_value()
        if not name:
            return
        
        age_input = IntInput(
            prompt="请输入年龄",
            min_value=1,
            max_value=120,
            allow_empty=False,
            max_retries=3
        )
        age_input.render()
        age = age_input.get_value()
        if age is None:
            return
        
        score_input = FloatInput(
            prompt="请输入成绩",
            min_value=0.0,
            max_value=100.0,
            allow_empty=False,
            max_retries=3
        )
        score_input.render()
        score = score_input.get_value()
        if score is None:
            return
        
        dto = self._service.add_student(student_id, name, age, score)
        print_success(f"学生添加成功：{dto.student_id} - {dto.name}")
    
    @error_handler()
    def handle_remove_student(self) -> None:
        print_header("删除学生（移到回收站）")
        
        student_id_input = TextInput(
            prompt="请输入要删除的学生学号",
            allow_empty=False,
            max_retries=2
        )
        student_id_input.render()
        student_id = student_id_input.get_value()
        if not student_id:
            return
        
        dto = self._service.get_student(student_id)
        if not dto:
            print_error(f"学号 {student_id} 的学生不存在")
            return
        
        print_info(f"找到学生: {dto.student_id} - {dto.name}")
        
        confirm = ConfirmDialog(
            message=f"确定要删除学生 {dto.name} 吗？",
            default_value=False,
            danger=True
        )
        confirm.render()
        
        if not confirm.get_value():
            print_info("操作已取消")
            return
        
        reason_input = TextInput(
            prompt="请输入删除原因（可选）",
            allow_empty=True
        )
        reason_input.render()
        reason = reason_input.get_value() or ""
        
        success = self._service.remove_student(student_id, reason)
        
        if success:
            print_success(f"学生 {dto.name} 已移到回收站")
        else:
            print_error("删除失败")
    
    @error_handler()
    def handle_update_student(self) -> None:
        print_header("修改学生信息")
        
        student_id_input = TextInput(
            prompt="请输入要修改的学生学号",
            allow_empty=False,
            max_retries=2
        )
        student_id_input.render()
        student_id = student_id_input.get_value()
        if not student_id:
            return
        
        dto = self._service.get_student_or_raise(student_id)
        
        print_info(f"当前信息: 学号={dto.student_id}, 姓名={dto.name}")
        if self._service.can_view_field("age"):
            print(f"                    年龄={dto.age}")
        if self._service.can_view_field("score"):
            print(f"                    成绩={dto.score}")
        print()
        print("提示：直接按回车保持原值，输入 'q' 跳过该字段")
        print()
        
        updates: Dict[str, Any] = {}
        
        if self._service.can_edit_field("name"):
            name_input = TextInput(
                prompt=f"姓名 (当前: {dto.name})",
                default_value=dto.name,
                allow_empty=False
            )
            name_input.render()
            new_name = name_input.get_value()
            if new_name and new_name != dto.name:
                updates["name"] = new_name
        
        if self._service.can_edit_field("age"):
            age_input = IntInput(
                prompt=f"年龄 (当前: {dto.age})",
                default_value=dto.age,
                min_value=1,
                max_value=120
            )
            age_input.render()
            new_age = age_input.get_value()
            if new_age is not None and new_age != dto.age:
                updates["age"] = new_age
        
        if self._service.can_edit_field("score"):
            score_input = FloatInput(
                prompt=f"成绩 (当前: {dto.score})",
                default_value=dto.score,
                min_value=0.0,
                max_value=100.0
            )
            score_input.render()
            new_score = score_input.get_value()
            if new_score is not None and new_score != dto.score:
                updates["score"] = new_score
        
        if not updates:
            print_info("没有修改任何字段")
            return
        
        updated = self._service.update_student(
            student_id,
            name=updates.get("name"),
            age=updates.get("age"),
            score=updates.get("score")
        )
        
        print_success(f"学生 {updated.name} 信息已更新")
    
    @error_handler()
    def handle_query_student(self) -> None:
        print_header("查询学生信息")
        
        print("\n查询方式：")
        print("1. 按学号查询")
        print("2. 按姓名模糊查询")
        print("3. 按成绩范围查询")
        print("4. 按年龄范围查询")
        print("\n0. 取消")
        
        choice_input = IntInput(
            prompt="请选择查询方式",
            min_value=0,
            max_value=4,
            allow_empty=False
        )
        choice_input.render()
        choice = choice_input.get_value()
        
        if choice == 0:
            print_info("查询已取消")
            return
        
        if choice == 1:
            student_id_input = TextInput(prompt="请输入学号", allow_empty=False)
            student_id_input.render()
            student_id = student_id_input.get_value()
            
            if student_id:
                dto = self._service.get_student(student_id)
                if dto:
                    self._display_students([dto], "查询结果")
                else:
                    print_info("未找到该学生")
        
        elif choice == 2:
            keyword_input = TextInput(prompt="请输入姓名关键词", allow_empty=False)
            keyword_input.render()
            keyword = keyword_input.get_value()
            
            if keyword:
                results = self._service.search_by_name(keyword)
                self._display_students(results, f"姓名包含 '{keyword}' 的学生")
        
        elif choice == 3:
            min_input = FloatInput(prompt="最低分", min_value=0.0, max_value=100.0)
            min_input.render()
            min_score = min_input.get_value()
            
            max_input = FloatInput(prompt="最高分", min_value=0.0, max_value=100.0)
            max_input.render()
            max_score = max_input.get_value()
            
            if min_score is not None and max_score is not None:
                results = self._service.search_by_score_range(min_score, max_score)
                self._display_students(results, f"成绩在 {min_score}-{max_score} 的学生")
        
        elif choice == 4:
            min_input = IntInput(prompt="最小年龄", min_value=1, max_value=120)
            min_input.render()
            min_age = min_input.get_value()
            
            max_input = IntInput(prompt="最大年龄", min_value=1, max_value=120)
            max_input.render()
            max_age = max_input.get_value()
            
            if min_age is not None and max_age is not None:
                results = self._service.search_by_age_range(min_age, max_age)
                self._display_students(results, f"年龄在 {min_age}-{max_age} 的学生")
    
    @error_handler()
    def handle_list_students(self) -> None:
        students = self._service.get_all_students()
        count = len(students)
        
        if count == 0:
            print_info("暂无学生数据")
            return
        
        self._display_students(students, f"所有学生 ({count}人)")
    
    @error_handler()
    def handle_sort_students(self) -> None:
        print_header("排序学生")
        
        print("\n排序字段：")
        print("1. 按学号")
        print("2. 按姓名")
        print("3. 按年龄")
        print("4. 按成绩")
        print("\n0. 取消")
        
        field_input = IntInput(
            prompt="请选择排序字段",
            min_value=0,
            max_value=4
        )
        field_input.render()
        field_choice = field_input.get_value()
        
        if field_choice == 0:
            print_info("排序已取消")
            return
        
        field_map = {
            1: "student_id",
            2: "name",
            3: "age",
            4: "score"
        }
        field = field_map[field_choice]
        
        print("\n排序方式：")
        print("1. 升序")
        print("2. 降序")
        
        order_input = IntInput(prompt="请选择排序方式", min_value=1, max_value=2)
        order_input.render()
        order_choice = order_input.get_value()
        
        reverse = (order_choice == 2)
        
        sorted_students = self._service.sort_students(field, reverse)
        order_label = "降序" if reverse else "升序"
        
        self._display_students(sorted_students, f"按{field.replace('_', '')} {order_label}")
    
    @error_handler()
    def handle_statistics(self) -> None:
        stats = self._service.get_statistics()
        self._display_statistics(stats)
    
    @error_handler()
    def handle_switch_storage(self) -> None:
        print_warning("存储切换功能需要在新架构中重新实现")
        print_info("当前使用服务层统一管理存储")
    
    @error_handler()
    def handle_save_config(self) -> None:
        print_info("配置保存通过存储层自动处理")
        print_success("当前数据已持久化")
    
    @error_handler()
    def handle_import_data(self) -> None:
        print_header("导入数据")
        
        file_input = TextInput(
            prompt="请输入导入文件路径 (JSON 或 CSV)",
            allow_empty=False
        )
        file_input.render()
        file_path = file_input.get_value()
        if not file_path:
            return
        
        print("\n导入模式：")
        print("1. 追加模式（忽略重复学号）")
        print("2. 更新模式（更新重复学号）")
        print("3. 覆盖模式（清空现有数据后导入）")
        print("\n0. 取消")
        
        mode_input = IntInput(prompt="请选择导入模式", min_value=0, max_value=3)
        mode_input.render()
        mode_choice = mode_input.get_value()
        
        if mode_choice == 0:
            print_info("导入已取消")
            return
        
        mode_map = {
            1: ImportMode.APPEND,
            2: ImportMode.UPDATE,
            3: ImportMode.OVERWRITE
        }
        mode = mode_map[mode_choice]
        
        if mode == ImportMode.OVERWRITE:
            confirm = ConfirmDialog(
                message="覆盖模式将清空现有数据，确定继续吗？",
                default_value=False,
                danger=True
            )
            confirm.render()
            if not confirm.get_value():
                print_info("导入已取消")
                return
        
        print_info(f"正在导入数据: {file_path}")
        
        result = self._service.import_students(file_path, mode)
        
        print_success(f"\n导入完成:")
        print(f"  总记录数: {result.total_count}")
        print(f"  成功导入: {result.success_count}")
        print(f"  跳过记录: {result.skipped_count}")
        print(f"  错误记录: {result.error_count}")
        
        if result.errors:
            print_warning(f"错误详情:")
            for err in result.errors[:5]:
                print(f"  - {err}")
            if len(result.errors) > 5:
                print(f"  ... 还有 {len(result.errors) - 5} 条错误")
    
    @error_handler()
    def handle_export_data(self) -> None:
        print_header("导出数据")
        
        file_input = TextInput(
            prompt="请输入导出文件路径 (JSON 或 CSV)",
            allow_empty=False
        )
        file_input.render()
        file_path = file_input.get_value()
        if not file_path:
            return
        
        students = self._service.get_all_students()
        
        if not students:
            print_warning("没有数据可导出")
            return
        
        print_info(f"正在导出 {len(students)} 条数据到: {file_path}")
        
        result = self._service.export_students(file_path, students)
        
        if result.success:
            print_success(f"导出成功: {result.exported_count} 条记录")
        else:
            print_error(f"导出失败: {result.message}")
    
    @error_handler()
    def handle_view_recycle_bin(self) -> None:
        items = self._service.get_recycle_bin_items()
        self._display_recycle_bin(items)
    
    @error_handler()
    def handle_restore_student(self) -> None:
        print_header("从回收站恢复")
        
        items = self._service.get_recycle_bin_items()
        
        if not items:
            print_info("回收站为空，无可恢复数据")
            return
        
        self._display_recycle_bin(items)
        
        recycle_id_input = TextInput(
            prompt="请输入要恢复的回收ID",
            allow_empty=False
        )
        recycle_id_input.render()
        recycle_id = recycle_id_input.get_value()
        
        if not recycle_id:
            return
        
        found = None
        for item in items:
            if item.recycle_id == recycle_id:
                found = item
                break
        
        if not found:
            print_error(f"未找到回收ID: {recycle_id}")
            return
        
        confirm = ConfirmDialog(
            message=f"确定要恢复学生 {found.student_data.get('name', 'N/A')} 吗？",
            default_value=False
        )
        confirm.render()
        
        if not confirm.get_value():
            print_info("恢复已取消")
            return
        
        success = self._service.restore_student(recycle_id)
        
        if success:
            print_success("学生已恢复")
        else:
            print_error("恢复失败")
    
    @error_handler()
    def handle_purge_recycle_bin(self) -> None:
        count = self._service.get_recycle_bin_count()
        
        if count == 0:
            print_info("回收站为空")
            return
        
        confirm = ConfirmDialog(
            message=f"清空回收站将永久删除 {count} 条记录，此操作不可恢复，确定继续吗？",
            default_value=False,
            danger=True
        )
        confirm.render()
        
        if not confirm.get_value():
            print_info("操作已取消")
            return
        
        confirm2 = ConfirmDialog(
            message="再次确认：确定要永久删除所有回收站记录吗？",
            default_value=False,
            danger=True
        )
        confirm2.render()
        
        if not confirm2.get_value():
            print_info("操作已取消")
            return
        
        purged = self._service.purge_recycle_bin()
        print_success(f"已永久删除 {purged} 条记录")
    
    @error_handler()
    def handle_view_audit_log(self) -> None:
        print_header("查看操作日志")
        
        print("\n日志筛选：")
        print("1. 最近50条（默认）")
        print("2. 按操作类型筛选")
        print("3. 按操作人筛选")
        print("\n0. 取消")
        
        choice_input = IntInput(prompt="请选择", min_value=0, max_value=3)
        choice_input.render()
        choice = choice_input.get_value()
        
        if choice == 0:
            return
        
        logs = []
        if choice == 1:
            logs = self._service.get_audit_logs(limit=50)
        elif choice == 2:
            print("\n操作类型：")
            print("1. 添加")
            print("2. 修改")
            print("3. 删除")
            print("4. 恢复")
            print("5. 导入")
            print("6. 导出")
            
            type_input = IntInput(prompt="请选择操作类型", min_value=1, max_value=6)
            type_input.render()
            type_choice = type_input.get_value()
            
            type_map = {
                1: OperationType.ADD,
                2: OperationType.UPDATE,
                3: OperationType.DELETE,
                4: OperationType.RESTORE,
                5: OperationType.IMPORT,
                6: OperationType.EXPORT
            }
            op_type = type_map[type_choice]
            logs = self._service.get_audit_logs(operation_type=op_type, limit=50)
        
        elif choice == 3:
            operator_input = TextInput(prompt="请输入操作人姓名", allow_empty=False)
            operator_input.render()
            operator = operator_input.get_value()
            if operator:
                logs = self._service.get_audit_logs(operator=operator, limit=50)
        
        self._display_audit_logs(logs)
    
    def handle_exit(self) -> None:
        confirm = ConfirmDialog(
            message="确定要退出系统吗？",
            default_value=False
        )
        confirm.render()
        
        if confirm.get_value():
            print_info("正在退出...")
            self._running = False
    
    def run(self) -> None:
        self._running = True
        
        print_header("学生管理系统 v2.1.0 启动")
        
        while self._running:
            try:
                menu_items = self._display_menu()
                
                choice_input = IntInput(
                    prompt="请选择操作",
                    min_value=0,
                    max_value=99
                )
                choice_input.render()
                choice = choice_input.get_value()
                
                if choice == 0:
                    self.handle_exit()
                    continue
                
                menu_info = self._menu_index.get_menu(choice)
                
                if not menu_info:
                    print_error(f"无效的选择: {choice}")
                    continue
                
                menu_id, menu_item = menu_info
                
                handler_name = menu_item.handler
                if not handler_name:
                    print_error(f"菜单项 '{menu_item.label}' 没有配置处理器")
                    continue
                
                handler = getattr(self, handler_name, None)
                if not handler:
                    print_error(f"处理器 '{handler_name}' 不存在")
                    continue
                
                print()
                handler()
            
            except OperationCancelledError:
                continue
            
            except Exception as e:
                print_error(get_friendly_message(e))
        
        print_success("感谢使用，再见！")
