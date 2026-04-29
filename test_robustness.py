# -*- coding: utf-8 -*-
import os
import sys
import tempfile
import json

if sys.version_info >= (3, 7) and sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')

from models import Student
from storage import JSONStorage, CSVStorage, SQLiteStorage
from system import StudentSystem
from utils import (
    parse_int, parse_float,
    is_valid_student_id, is_valid_name,
    is_valid_age, is_valid_score
)


def test_validation_utils():
    print("\n[测试] 验证工具函数...")
    
    assert parse_int("123") == 123
    assert parse_int("abc") is None
    assert parse_int("123", min_val=100, max_val=200) == 123
    assert parse_int("50", min_val=100) is None
    assert parse_int("250", max_val=200) is None
    
    assert parse_float("123.5") == 123.5
    assert parse_float("abc") is None
    assert parse_float("50.5", min_val=0, max_val=100) == 50.5
    assert parse_float("-10", min_val=0) is None
    assert parse_float("105", max_val=100) is None
    
    assert is_valid_student_id("S001") == True
    assert is_valid_student_id("") == False
    assert is_valid_student_id("   ") == False
    
    assert is_valid_name("张三") == True
    assert is_valid_name("") == False
    
    assert is_valid_age(18) == True
    assert is_valid_age(0) == False
    assert is_valid_age(-5) == False
    
    assert is_valid_score(85.5) == True
    assert is_valid_score(0) == True
    assert is_valid_score(100) == True
    assert is_valid_score(-1) == False
    assert is_valid_score(105) == False
    
    print("  [OK] 验证工具函数测试通过")


def test_core_boundary_conditions():
    print("\n[测试] 核心层边界条件...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        json_path = os.path.join(tmpdir, "test.json")
        storage = JSONStorage(json_path, backup_enabled=False)
        system = StudentSystem(storage)
        
        assert system.get_student_count() == 0
        assert system.get_student_by_id("nonexistent") is None
        
        stats = system.get_statistics()
        assert stats['total'] == 0
        assert stats['average_score'] == 0.0
        
        assert system.add_student("", "张三", 20, 85.5) == False
        assert system.add_student("S001", "", 20, 85.5) == False
        assert system.add_student("S001", "张三", 0, 85.5) == False
        assert system.add_student("S001", "张三", 20, -1) == False
        assert system.add_student("S001", "张三", 20, 105) == False
        
        assert system.get_student_count() == 0
        
        assert system.add_student("S001", "张三", 20, 85.5) == True
        assert system.get_student_count() == 1
        
        assert system.add_student("S001", "李四", 21, 90.0) == False
        assert system.get_student_count() == 1
        
        assert system.remove_student("") == False
        assert system.remove_student("nonexistent") == False
        assert system.get_student_count() == 1
        
        assert system.update_student("", name="新名字") == False
        assert system.update_student("nonexistent", name="新名字") == False
        assert system.update_student("S001", name="") == False
        assert system.update_student("S001", age=0) == False
        assert system.update_student("S001", score=105) == False
        
        student = system.get_student_by_id("S001")
        assert student.name == "张三"
        assert student.age == 20
        assert student.score == 85.5
        
        students = system.search_by_score_range(90, 80)
        assert students == []
        
        students = system.search_by_score_range(-10, 50)
        assert students == []
        
        students = system.search_by_age_range(25, 20)
        assert students == []
        
        students = system.search_by_age_range(0, 10)
        assert students == []
        
        students = system.search_by_name(None)
        assert students == []
        
        students = system.sort_students("invalid_key")
        assert len(students) == 1
        
        assert system.remove_student("S001") == True
        assert system.get_student_count() == 0
        
        students = system.get_all_students()
        assert students == []
        
        stats = system.get_statistics()
        assert stats['total'] == 0
        
        print("  [OK] 核心层边界条件测试通过")


def test_json_storage_robustness():
    print("\n[测试] JSONStorage 容错性...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        json_path = os.path.join(tmpdir, "test.json")
        
        storage = JSONStorage(json_path, backup_enabled=False)
        assert storage.load() == []
        
        with open(json_path, 'w', encoding='utf-8') as f:
            f.write("{not valid json}")
        
        students = storage.load()
        assert students == []
        assert storage.get_last_error() is not None
        
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump({"key": "value"}, f)
        
        students = storage.load()
        assert students == []
        
        valid_data = [
            {"student_id": "S001", "name": "张三", "age": 20, "score": 85.5},
            {"student_id": "", "name": "无效", "age": 20, "score": 85.5},
            {"student_id": "S003", "name": "李四", "age": -5, "score": 85.5},
            {"student_id": "S004", "name": "王五", "age": 20, "score": 150},
            {"student_id": "S005", "name": "赵六", "age": 21, "score": 90.0},
            "not a dict",
        ]
        
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(valid_data, f)
        
        students = storage.load()
        assert len(students) == 2
        assert storage.get_skipped_records() == 4
        
        student_ids = [s.student_id for s in students]
        assert "S001" in student_ids
        assert "S005" in student_ids
        
        with open(json_path, 'w', encoding='utf-8') as f:
            f.write("")
        
        students = storage.load()
        assert students == []
        
        valid_students = [
            Student("S001", "张三", 20, 85.5),
            Student("S002", "李四", 21, 90.0)
        ]
        storage.save(valid_students)
        
        students = storage.load()
        assert len(students) == 2
        
        print("  [OK] JSONStorage 容错性测试通过")


def test_csv_storage_robustness():
    print("\n[测试] CSVStorage 容错性...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        csv_path = os.path.join(tmpdir, "test.csv")
        
        storage = CSVStorage(csv_path, backup_enabled=False)
        assert storage.load() == []
        
        with open(csv_path, 'w', encoding='utf-8') as f:
            f.write("")
        
        students = storage.load()
        assert students == []
        
        invalid_csv = """student_id,name,age,score
S001,张三,20,85.5
,无效,20,85.5
S003,李四,-5,85.5
S004,王五,20,150
S005,赵六,21,90.0
S006,钱七,abc,85.5
"""
        
        with open(csv_path, 'w', encoding='utf-8', newline='') as f:
            f.write(invalid_csv)
        
        students = storage.load()
        assert len(students) == 2
        assert storage.get_skipped_records() == 4
        
        student_ids = [s.student_id for s in students]
        assert "S001" in student_ids
        assert "S005" in student_ids
        
        with open(csv_path, 'w', encoding='utf-8') as f:
            f.write("wrong,columns,here\n1,2,3")
        
        students = storage.load()
        assert students == []
        
        valid_students = [
            Student("S001", "张三", 20, 85.5),
            Student("S002", "李四", 21, 90.0)
        ]
        storage.save(valid_students)
        
        students = storage.load()
        assert len(students) == 2
        
        print("  [OK] CSVStorage 容错性测试通过")


def test_sqlite_storage_robustness():
    print("\n[测试] SQLiteStorage 容错性...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        
        storage = SQLiteStorage(db_path, backup_enabled=False)
        assert storage.load() == []
        
        valid_students = [
            Student("S001", "张三", 20, 85.5),
            Student("S002", "李四", 21, 90.0)
        ]
        storage.save(valid_students)
        
        students = storage.load()
        assert len(students) == 2
        
        import sqlite3
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute('DROP TABLE students')
        conn.commit()
        conn.close()
        
        students = storage.load()
        assert students == []
        
        storage2 = SQLiteStorage(db_path, backup_enabled=False)
        storage2.save(valid_students)
        students = storage2.load()
        assert len(students) == 2
        
        print("  [OK] SQLiteStorage 容错性测试通过")


def test_student_system_integration():
    print("\n[测试] StudentSystem 集成测试...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        json_path = os.path.join(tmpdir, "test.json")
        storage = JSONStorage(json_path, backup_enabled=False)
        system = StudentSystem(storage)
        
        assert system.add_student("S001", "张三", 20, 85.5) == True
        assert system.add_student("S002", "李四", 21, 55.0) == True
        assert system.add_student("S003", "张三丰", 22, 95.0) == True
        assert system.add_student("S004", "王五", 19, 70.0) == True
        
        stats = system.get_statistics()
        assert stats['total'] == 4
        assert abs(stats['average_score'] - (85.5 + 55 + 95 + 70) / 4) < 0.01
        assert stats['pass_rate'] == 75.0
        assert stats['max_score'] == 95.0
        assert stats['min_score'] == 55.0
        
        results = system.search_by_name("张")
        assert len(results) == 2
        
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
        
        assert system.update_student("S001", name="张大三", score=88.0) == True
        student = system.get_student_by_id("S001")
        assert student.name == "张大三"
        assert student.score == 88.0
        
        assert system.remove_student("S004") == True
        assert system.get_student_count() == 3
        
        system2 = StudentSystem(storage)
        assert system2.get_student_count() == 3
        
        print("  [OK] StudentSystem 集成测试通过")


def test_backup_functionality():
    print("\n[测试] 备份功能...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        json_path = os.path.join(tmpdir, "test.json")
        backup_path = json_path + ".bak"
        
        storage = JSONStorage(json_path, backup_enabled=True)
        
        students = [
            Student("S001", "张三", 20, 85.5),
        ]
        storage.save(students)
        
        assert not os.path.exists(backup_path)
        
        storage.save(students)
        assert os.path.exists(backup_path)
        
        storage_no_backup = JSONStorage(json_path, backup_enabled=False)
        storage_no_backup.save(students)
        
        print("  [OK] 备份功能测试通过")


def test_empty_student_edge_cases():
    print("\n[测试] 空学生数据边界情况...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        json_path = os.path.join(tmpdir, "test.json")
        storage = JSONStorage(json_path, backup_enabled=False)
        system = StudentSystem(storage)
        
        assert system.get_all_students() == []
        
        students = system.search_by_name("any")
        assert students == []
        
        students = system.search_by_score_range(0, 100)
        assert students == []
        
        students = system.search_by_age_range(1, 100)
        assert students == []
        
        students = system.sort_students("student_id")
        assert students == []
        
        students = system.sort_students("score", reverse=True)
        assert students == []
        
        stats = system.get_statistics()
        assert stats == {
            "total": 0,
            "average_score": 0.0,
            "pass_rate": 0.0,
            "max_score": 0.0,
            "min_score": 0.0
        }
        
        assert system.get_student_by_id("anything") is None
        
        assert system.remove_student("anything") == False
        
        assert system.update_student("anything", name="test") == False
        
        print("  [OK] 空学生数据边界情况测试通过")


def main():
    print("="*70)
    print("健壮性测试套件")
    print("="*70)
    
    try:
        test_validation_utils()
        test_core_boundary_conditions()
        test_json_storage_robustness()
        test_csv_storage_robustness()
        test_sqlite_storage_robustness()
        test_student_system_integration()
        test_backup_functionality()
        test_empty_student_edge_cases()
        
        print("\n" + "="*70)
        print("[OK] 所有健壮性测试通过！")
        print("="*70)
        return 0
    except Exception as e:
        print(f"\n[FAIL] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
