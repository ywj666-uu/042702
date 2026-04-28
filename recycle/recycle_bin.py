import json
import os
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field, asdict

from models import Student


@dataclass
class RecycledItem:
    student_id: str
    student_data: Dict[str, Any]
    deleted_at: str
    deleted_by: str
    deleted_by_role: str
    delete_reason: str = ""
    recycle_id: str = ""
    
    def __post_init__(self):
        if not self.recycle_id:
            timestamp_obj = datetime.fromisoformat(self.deleted_at.replace('Z', '+00:00'))
            self.recycle_id = f"RB_{timestamp_obj.strftime('%Y%m%d%H%M%S')}_{self.student_id}"
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RecycledItem':
        return cls(**data)
    
    def restore_student(self) -> Student:
        return Student.from_dict(self.student_data)


class RecycleBin:
    def __init__(self, 
                 recycle_file: str = "recycle_bin.json",
                 auto_purge_days: Optional[int] = 30,
                 max_items: int = 1000):
        self.recycle_file = recycle_file
        self.auto_purge_days = auto_purge_days
        self.max_items = max_items
        self._items: Dict[str, RecycledItem] = {}
        self._load_items()
    
    def _load_items(self):
        if not os.path.exists(self.recycle_file):
            self._items = {}
            return
        
        try:
            with open(self.recycle_file, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if not content:
                    self._items = {}
                    return
                
                data = json.loads(content)
                if isinstance(data, dict):
                    self._items = {
                        rid: RecycledItem.from_dict(item_data)
                        for rid, item_data in data.items()
                    }
                else:
                    self._items = {}
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            print(f"警告：加载回收站数据失败: {e}，创建新回收站")
            self._items = {}
        except Exception as e:
            print(f"警告：加载回收站时发生未知错误: {e}")
            self._items = {}
        
        self._auto_purge()
    
    def _save_items(self) -> bool:
        try:
            if len(self._items) > self.max_items:
                sorted_items = sorted(
                    self._items.values(),
                    key=lambda x: x.deleted_at,
                    reverse=True
                )
                self._items = {
                    item.recycle_id: item 
                    for item in sorted_items[:self.max_items]
                }
            
            data = {rid: item.to_dict() for rid, item in self._items.items()}
            with open(self.recycle_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"警告：保存回收站数据失败: {e}")
            return False
    
    def _auto_purge(self):
        if self.auto_purge_days is None:
            return
        
        cutoff_time = (datetime.now() - timedelta(days=self.auto_purge_days)).isoformat()
        
        items_to_remove = [
            rid for rid, item in self._items.items()
            if item.deleted_at < cutoff_time
        ]
        
        for rid in items_to_remove:
            del self._items[rid]
        
        if items_to_remove:
            print(f"提示：已自动清理 {len(items_to_remove)} 条超过 {self.auto_purge_days} 天的回收站数据")
            self._save_items()
    
    def add(self, 
            student: Student,
            deleted_by: str,
            deleted_by_role: str = "unknown",
            reason: str = "") -> Optional[str]:
        
        try:
            student_data = student.to_dict()
            deleted_at = datetime.now().isoformat()
            
            item = RecycledItem(
                student_id=student.student_id,
                student_data=student_data,
                deleted_at=deleted_at,
                deleted_by=deleted_by,
                deleted_by_role=deleted_by_role,
                delete_reason=reason
            )
            
            self._items[item.recycle_id] = item
            self._save_items()
            
            return item.recycle_id
        except Exception as e:
            print(f"添加到回收站失败: {e}")
            return None
    
    def get(self, recycle_id: str) -> Optional[RecycledItem]:
        return self._items.get(recycle_id)
    
    def get_by_student_id(self, student_id: str) -> List[RecycledItem]:
        return [
            item for item in self._items.values()
            if item.student_id == student_id
        ]
    
    def get_all(self) -> List[RecycledItem]:
        return sorted(
            self._items.values(),
            key=lambda x: x.deleted_at,
            reverse=True
        )
    
    def restore(self, recycle_id: str) -> Optional[Student]:
        item = self._items.get(recycle_id)
        if not item:
            return None
        
        try:
            student = item.restore_student()
            del self._items[recycle_id]
            self._save_items()
            return student
        except Exception as e:
            print(f"恢复数据失败: {e}")
            return None
    
    def remove(self, recycle_id: str) -> bool:
        if recycle_id not in self._items:
            return False
        
        try:
            del self._items[recycle_id]
            self._save_items()
            return True
        except Exception as e:
            print(f"永久删除失败: {e}")
            return False
    
    def purge_all(self) -> int:
        count = len(self._items)
        self._items = {}
        self._save_items()
        return count
    
    def purge_older_than(self, days: int) -> int:
        cutoff_time = (datetime.now() - timedelta(days=days)).isoformat()
        
        items_to_remove = [
            rid for rid, item in self._items.items()
            if item.deleted_at < cutoff_time
        ]
        
        for rid in items_to_remove:
            del self._items[rid]
        
        if items_to_remove:
            self._save_items()
        
        return len(items_to_remove)
    
    def get_count(self) -> int:
        return len(self._items)
    
    def is_empty(self) -> bool:
        return len(self._items) == 0
