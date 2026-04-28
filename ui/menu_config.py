from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
from collections import OrderedDict


class MenuGroup(Enum):
    STUDENT_MANAGEMENT = "学生管理"
    DATA_MANAGEMENT = "数据管理"
    RECYCLE_BIN = "回收站"
    AUDIT_LOG = "审计日志"
    SYSTEM = "系统"


@dataclass
class MenuItem:
    menu_id: str
    display_order: int
    label: str
    group: MenuGroup
    description: str = ""
    handler: str = ""
    requires_permission: Optional[str] = None
    enabled: bool = True
    hidden: bool = False
    shortcut: Optional[str] = None


class MenuConfig:
    def __init__(self):
        self._menus: OrderedDict[str, MenuItem] = OrderedDict()
        self._groups: List[MenuGroup] = []
        self._init_default_menus()
    
    def _init_default_menus(self):
        default_menus = [
            MenuItem(
                menu_id="add_student",
                display_order=1,
                label="添加学生",
                group=MenuGroup.STUDENT_MANAGEMENT,
                description="添加新学生信息",
                handler="handle_add_student",
                requires_permission="ADD_STUDENT"
            ),
            MenuItem(
                menu_id="remove_student",
                display_order=2,
                label="删除学生（移到回收站）",
                group=MenuGroup.STUDENT_MANAGEMENT,
                description="删除学生并移到回收站",
                handler="handle_remove_student",
                requires_permission="DELETE_STUDENT"
            ),
            MenuItem(
                menu_id="update_student",
                display_order=3,
                label="修改学生信息",
                group=MenuGroup.STUDENT_MANAGEMENT,
                description="修改学生信息",
                handler="handle_update_student",
                requires_permission="EDIT_STUDENT_NAME"
            ),
            MenuItem(
                menu_id="query_student",
                display_order=4,
                label="查询学生信息",
                group=MenuGroup.STUDENT_MANAGEMENT,
                description="按条件查询学生",
                handler="handle_query_student"
            ),
            MenuItem(
                menu_id="list_students",
                display_order=5,
                label="显示所有学生",
                group=MenuGroup.STUDENT_MANAGEMENT,
                description="显示所有学生列表",
                handler="handle_list_students"
            ),
            MenuItem(
                menu_id="sort_students",
                display_order=6,
                label="排序学生",
                group=MenuGroup.STUDENT_MANAGEMENT,
                description="按条件排序学生",
                handler="handle_sort_students"
            ),
            MenuItem(
                menu_id="statistics",
                display_order=7,
                label="统计信息",
                group=MenuGroup.STUDENT_MANAGEMENT,
                description="显示班级统计信息",
                handler="handle_statistics"
            ),
            
            MenuItem(
                menu_id="switch_storage",
                display_order=8,
                label="切换数据存储方式",
                group=MenuGroup.DATA_MANAGEMENT,
                description="切换数据存储方式",
                handler="handle_switch_storage"
            ),
            MenuItem(
                menu_id="save_config",
                display_order=9,
                label="保存当前配置",
                group=MenuGroup.DATA_MANAGEMENT,
                description="保存当前配置",
                handler="handle_save_config"
            ),
            MenuItem(
                menu_id="import_data",
                display_order=10,
                label="导入数据 (JSON/CSV)",
                group=MenuGroup.DATA_MANAGEMENT,
                description="从文件导入数据",
                handler="handle_import_data",
                requires_permission="IMPORT_DATA"
            ),
            MenuItem(
                menu_id="export_data",
                display_order=11,
                label="导出数据 (JSON/CSV)",
                group=MenuGroup.DATA_MANAGEMENT,
                description="导出数据到文件",
                handler="handle_export_data",
                requires_permission="EXPORT_DATA"
            ),
            
            MenuItem(
                menu_id="view_recycle_bin",
                display_order=12,
                label="查看回收站",
                group=MenuGroup.RECYCLE_BIN,
                description="查看回收站中的已删除数据",
                handler="handle_view_recycle_bin",
                requires_permission="VIEW_RECYCLE_BIN"
            ),
            MenuItem(
                menu_id="restore_student",
                display_order=13,
                label="从回收站恢复",
                group=MenuGroup.RECYCLE_BIN,
                description="从回收站恢复学生",
                handler="handle_restore_student",
                requires_permission="RESTORE_STUDENT"
            ),
            MenuItem(
                menu_id="purge_recycle_bin",
                display_order=14,
                label="清空回收站",
                group=MenuGroup.RECYCLE_BIN,
                description="永久删除回收站中的数据",
                handler="handle_purge_recycle_bin",
                requires_permission="PURGE_RECYCLE_BIN"
            ),
            
            MenuItem(
                menu_id="view_audit_log",
                display_order=15,
                label="查看操作日志",
                group=MenuGroup.AUDIT_LOG,
                description="查看操作审计日志",
                handler="handle_view_audit_log",
                requires_permission="VIEW_AUDIT_LOG"
            ),
            
            MenuItem(
                menu_id="exit",
                display_order=0,
                label="退出系统",
                group=MenuGroup.SYSTEM,
                description="退出学生管理系统",
                handler="handle_exit"
            ),
        ]
        
        for menu in default_menus:
            self.add_menu(menu)
    
    def add_menu(self, menu: MenuItem) -> None:
        self._menus[menu.menu_id] = menu
        if menu.group not in self._groups:
            self._groups.append(menu.group)
    
    def remove_menu(self, menu_id: str) -> bool:
        if menu_id in self._menus:
            del self._menus[menu_id]
            return True
        return False
    
    def get_menu(self, menu_id: str) -> Optional[MenuItem]:
        return self._menus.get(menu_id)
    
    def get_all_menus(self) -> List[MenuItem]:
        return list(self._menus.values())
    
    def get_visible_menus(self, permission_checker: Optional[Callable] = None) -> List[MenuItem]:
        visible = []
        for menu in self._menus.values():
            if menu.hidden or not menu.enabled:
                continue
            if menu.requires_permission and permission_checker:
                if not permission_checker(menu.requires_permission):
                    continue
            visible.append(menu)
        return sorted(visible, key=lambda m: (
            self._groups.index(m.group) if m.group in self._groups else 999,
            m.display_order
        ))
    
    def get_menus_by_group(self, 
                           group: MenuGroup,
                           permission_checker: Optional[Callable] = None) -> List[MenuItem]:
        menus = [m for m in self._menus.values() if m.group == group and not m.hidden]
        if permission_checker:
            menus = [m for m in menus if not m.requires_permission or permission_checker(m.requires_permission)]
        return sorted(menus, key=lambda m: m.display_order)
    
    def get_groups(self) -> List[MenuGroup]:
        return list(self._groups)
    
    def register_custom_menu(self,
                             menu_id: str,
                             label: str,
                             group: MenuGroup,
                             handler: str,
                             display_order: int = 100,
                             requires_permission: Optional[str] = None,
                             description: str = "") -> None:
        menu = MenuItem(
            menu_id=menu_id,
            display_order=display_order,
            label=label,
            group=group,
            description=description,
            handler=handler,
            requires_permission=requires_permission
        )
        self.add_menu(menu)


menu_config = MenuConfig()
