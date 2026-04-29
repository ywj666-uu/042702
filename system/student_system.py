from typing import List, Optional, Callable
from models import Student
from storage import BaseStorage, JSONStorage


class StudentSystem:
    def __init__(self, storage: Optional[BaseStorage] = None):
        self._students: List[Student] = []
        self._storage = storage if storage else JSONStorage()
        self._load_data()

    def _load_data(self):
        try:
            self._students = self._storage.load()
        except Exception as e:
            print(f"加载数据时发生错误: {e}")
            self._students = []

    def _save_data(self) -> bool:
        try:
            return self._storage.save(self._students)
        except Exception as e:
            print(f"保存数据时发生错误: {e}")
            return False

    def add_student(self, student_id: str, name: str, age: int, score: float) -> bool:
        if student_id is None or not student_id.strip():
            print("错误：学号不能为空")
            return False
        
        if name is None or not name.strip():
            print("错误：姓名不能为空")
            return False
        
        if age is None or age <= 0:
            print("错误：年龄必须大于0")
            return False
        
        if score is None or not (0 <= score <= 100):
            print("错误：成绩必须在0-100之间")
            return False
        
        if self.get_student_by_id(student_id):
            print(f"错误：学号 {student_id} 已存在")
            return False
        
        try:
            student = Student(student_id, name, age, score)
            self._students.append(student)
            return self._save_data()
        except ValueError as e:
            print(f"添加学生失败：{e}")
            return False
        except Exception as e:
            print(f"添加学生时发生未知错误：{e}")
            return False

    def remove_student(self, student_id: str) -> bool:
        if student_id is None or not student_id.strip():
            print("错误：学号不能为空")
            return False
        
        student = self.get_student_by_id(student_id)
        if not student:
            print(f"错误：学号 {student_id} 不存在")
            return False
        
        try:
            self._students.remove(student)
            return self._save_data()
        except Exception as e:
            print(f"删除学生时发生错误：{e}")
            return False

    def update_student(self, student_id: str, name: Optional[str] = None, 
                        age: Optional[int] = None, score: Optional[float] = None) -> bool:
        if student_id is None or not student_id.strip():
            print("错误：学号不能为空")
            return False
        
        student = self.get_student_by_id(student_id)
        if not student:
            print(f"错误：学号 {student_id} 不存在")
            return False
        
        if name is not None and not name.strip():
            print("错误：姓名不能为空")
            return False
        
        if age is not None and age <= 0:
            print("错误：年龄必须大于0")
            return False
        
        if score is not None and not (0 <= score <= 100):
            print("错误：成绩必须在0-100之间")
            return False
        
        try:
            if name:
                student.name = name
            if age is not None:
                student.age = age
            if score is not None:
                student.score = score
            
            return self._save_data()
        except ValueError as e:
            print(f"更新学生失败：{e}")
            return False
        except Exception as e:
            print(f"更新学生时发生未知错误：{e}")
            return False

    def get_student_by_id(self, student_id: str) -> Optional[Student]:
        if student_id is None:
            return None
        
        student_id = student_id.strip()
        if not student_id:
            return None
        
        for student in self._students:
            if student.student_id == student_id:
                return student
        return None

    def get_all_students(self) -> List[Student]:
        return list(self._students)

    def search_students(self, condition: Callable[[Student], bool]) -> List[Student]:
        if condition is None:
            return []
        
        try:
            return [s for s in self._students if condition(s)]
        except Exception as e:
            print(f"搜索学生时发生错误：{e}")
            return []

    def search_by_name(self, name_keyword: str) -> List[Student]:
        if name_keyword is None:
            return []
        
        keyword = name_keyword.lower()
        return self.search_students(lambda s: keyword in s.name.lower())

    def search_by_score_range(self, min_score: float, max_score: float) -> List[Student]:
        if min_score is None or max_score is None:
            print("错误：成绩范围参数不能为空")
            return []
        
        if min_score > max_score:
            print(f"错误：最低分({min_score})不能大于最高分({max_score})")
            return []
        
        if min_score < 0 or max_score > 100:
            print("错误：成绩必须在0-100之间")
            return []
        
        return self.search_students(lambda s: min_score <= s.score <= max_score)

    def search_by_age_range(self, min_age: int, max_age: int) -> List[Student]:
        if min_age is None or max_age is None:
            print("错误：年龄范围参数不能为空")
            return []
        
        if min_age > max_age:
            print(f"错误：最小年龄({min_age})不能大于最大年龄({max_age})")
            return []
        
        if min_age <= 0:
            print("错误：年龄必须大于0")
            return []
        
        return self.search_students(lambda s: min_age <= s.age <= max_age)

    def sort_students(self, key: str, reverse: bool = False) -> List[Student]:
        key_map = {
            "student_id": lambda s: s.student_id,
            "name": lambda s: s.name,
            "age": lambda s: s.age,
            "score": lambda s: s.score
        }
        
        if key not in key_map:
            print(f"错误：不支持的排序字段 {key}")
            return list(self._students)
        
        try:
            return sorted(self._students, key=key_map[key], reverse=reverse)
        except Exception as e:
            print(f"排序时发生错误：{e}")
            return list(self._students)

    def get_statistics(self) -> dict:
        if not self._students:
            return {
                "total": 0,
                "average_score": 0.0,
                "pass_rate": 0.0,
                "max_score": 0.0,
                "min_score": 0.0
            }
        
        try:
            total = len(self._students)
            scores = [s.score for s in self._students]
            passed = len([s for s in self._students if s.score >= 60])
            
            return {
                "total": total,
                "average_score": round(sum(scores) / total, 2),
                "pass_rate": round((passed / total) * 100, 2),
                "max_score": max(scores),
                "min_score": min(scores)
            }
        except Exception as e:
            print(f"计算统计信息时发生错误：{e}")
            return {
                "total": 0,
                "average_score": 0.0,
                "pass_rate": 0.0,
                "max_score": 0.0,
                "min_score": 0.0
            }

    def get_student_count(self) -> int:
        return len(self._students)
