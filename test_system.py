# -*- coding: utf-8 -*-
import os
import sys
import tempfile

if sys.version_info >= (3, 7) and sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')

from models import Student
from storage import JSONStorage, CSVStorage, SQLiteStorage
from system import StudentSystem


def test_student_model():
    print("测试 Student 模型...")
    
    s = Student("S001", "张三", 20, 85.5)
    assert s.student_id == "S001"
    assert s.name == "张三"
    assert s.age == 20
    assert s.score == 85.5
    
    s.name = "李四"
    assert s.name == "李四"
    
    s.age = 21
    assert s.age == 21
    
    s.score = 90.0
    assert s.score == 90.0
    
    try:
        s.age = -5
        assert False, "应该抛出 ValueError"
    except ValueError:
        pass
    
    try:
        s.score = 105
        assert False, "应该抛出 ValueError"
    except ValueError:
        pass
    
    data = s.to_dict()
    assert data == {"student_id": "S001", "name": "李四", "age": 21, "score": 90.0}
    
    s2 = Student.from_dict(data)
    assert s2.student_id == "S001"
    assert s2.name == "李四"
    
    print("  [OK] Student 模型测试通过")


def test_json_storage():
    print("测试 JSONStorage...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        file_path = os.path.join(tmpdir, "test.json")
        storage = JSONStorage(file_path)
        
        students = [
            Student("S001", "张三", 20, 85.5),
            Student("S002", "李四", 21, 90.0)
        ]
        
        assert storage.save(students) == True
        
        loaded = storage.load()
        assert len(loaded) == 2
        assert loaded[0].student_id == "S001"
        assert loaded[1].name == "李四"
        
        print("  [OK] JSONStorage 测试通过")


def test_csv_storage():
    print("测试 CSVStorage...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        file_path = os.path.join(tmpdir, "test.csv")
        storage = CSVStorage(file_path)
        
        students = [
            Student("S001", "张三", 20, 85.5),
            Student("S002", "李四", 21, 90.0)
        ]
        
        assert storage.save(students) == True
        
        loaded = storage.load()
        assert len(loaded) == 2
        assert loaded[0].student_id == "S001"
        assert loaded[1].name == "李四"
        
        print("  [OK] CSVStorage 测试通过")


def test_sqlite_storage():
    print("测试 SQLiteStorage...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        storage = SQLiteStorage(db_path)
        
        students = [
            Student("S001", "张三", 20, 85.5),
            Student("S002", "李四", 21, 90.0)
        ]
        
        assert storage.save(students) == True
        
        loaded = storage.load()
        assert len(loaded) == 2
        assert loaded[0].student_id == "S001"
        assert loaded[1].name == "李四"
        
        print("  [OK] SQLiteStorage 测试通过")


def test_student_system_basic():
    print("测试 StudentSystem 基本功能...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        file_path = os.path.join(tmpdir, "test.json")
        storage = JSONStorage(file_path)
        system = StudentSystem(storage)
        
        assert system.add_student("S001", "张三", 20, 85.5) == True
        assert system.add_student("S002", "李四", 21, 90.0) == True
        assert system.add_student("S001", "王五", 22, 70.0) == False
        
        assert system.get_student_count() == 2
        
        s = system.get_student_by_id("S001")
        assert s is not None
        assert s.name == "张三"
        
        all_students = system.get_all_students()
        assert len(all_students) == 2
        
        assert system.update_student("S001", name="张三丰", score=95.0) == True
        s = system.get_student_by_id("S001")
        assert s.name == "张三丰"
        assert s.score == 95.0
        
        assert system.remove_student("S002") == True
        assert system.get_student_count() == 1
        assert system.get_student_by_id("S002") is None
        
        system2 = StudentSystem(storage)
        assert system2.get_student_count() == 1
        assert system2.get_student_by_id("S001").name == "张三丰"
        
        print("  [OK] StudentSystem 基本功能测试通过")


def test_student_system_advanced():
    print("测试 StudentSystem 高级功能...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        file_path = os.path.join(tmpdir, "test.json")
        storage = JSONStorage(file_path)
        system = StudentSystem(storage)
        
        system.add_student("S001", "张三", 20, 85.5)
        system.add_student("S002", "李四", 21, 55.0)
        system.add_student("S003", "张三丰", 22, 95.0)
        system.add_student("S004", "王五", 19, 70.0)
        
        results = system.search_by_name("张")
        assert len(results) == 2
        assert results[0].name in ["张三", "张三丰"]
        assert results[1].name in ["张三", "张三丰"]
        
        results = system.search_by_score_range(60, 90)
        assert len(results) == 2
        
        results = system.search_by_age_range(20, 21)
        assert len(results) == 2
        
        sorted_by_id = system.sort_students("student_id")
        assert sorted_by_id[0].student_id == "S001"
        assert sorted_by_id[-1].student_id == "S004"
        
        sorted_by_score_desc = system.sort_students("score", reverse=True)
        assert sorted_by_score_desc[0].score == 95.0
        assert sorted_by_score_desc[-1].score == 55.0
        
        stats = system.get_statistics()
        assert stats["total"] == 4
        assert abs(stats["average_score"] - (85.5 + 55 + 95 + 70) / 4) < 0.01
        assert stats["pass_rate"] == 75.0
        assert stats["max_score"] == 95.0
        assert stats["min_score"] == 55.0
        
        print("  [OK] StudentSystem 高级功能测试通过")


def main():
    print("="*60)
    print("开始测试学生管理系统...")
    print("="*60)
    
    try:
        test_student_model()
        test_json_storage()
        test_csv_storage()
        test_sqlite_storage()
        test_student_system_basic()
        test_student_system_advanced()
        
        print("\n" + "="*60)
        print("[OK] 所有测试通过！")
        print("="*60)
        return 0
    except Exception as e:
        print(f"\n[FAIL] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
