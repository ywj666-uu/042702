import sys
from models import Student
from storage import JSONStorage, CSVStorage, SQLiteStorage
from system import StudentSystem


def print_menu():
    print("\n" + "="*50)
    print("           学生管理系统")
    print("="*50)
    print("1. 添加学生")
    print("2. 删除学生")
    print("3. 修改学生信息")
    print("4. 查询学生信息")
    print("5. 显示所有学生")
    print("6. 排序学生")
    print("7. 统计信息")
    print("8. 切换数据存储方式")
    print("0. 退出系统")
    print("="*50)


def print_students(students):
    if not students:
        print("\n没有找到学生信息")
        return
    
    print("\n" + "-"*70)
    print(f"{'学号':<15}{'姓名':<15}{'年龄':<10}{'成绩':<10}")
    print("-"*70)
    for s in students:
        print(f"{s.student_id:<15}{s.name:<15}{s.age:<10}{s.score:<10}")
    print("-"*70)


def add_student_ui(system: StudentSystem):
    print("\n--- 添加学生 ---")
    student_id = input("请输入学号: ").strip()
    name = input("请输入姓名: ").strip()
    
    try:
        age = int(input("请输入年龄: ").strip())
        score = float(input("请输入成绩: ").strip())
    except ValueError:
        print("错误：年龄必须是整数，成绩必须是数字")
        return
    
    if system.add_student(student_id, name, age, score):
        print("成功：学生添加成功")
    else:
        print("失败：学生添加失败")


def remove_student_ui(system: StudentSystem):
    print("\n--- 删除学生 ---")
    student_id = input("请输入要删除的学生学号: ").strip()
    
    confirm = input(f"确定要删除学号为 {student_id} 的学生吗？(y/n): ").strip().lower()
    if confirm == 'y':
        if system.remove_student(student_id):
            print("成功：学生删除成功")
        else:
            print("失败：学生删除失败")
    else:
        print("操作已取消")


def update_student_ui(system: StudentSystem):
    print("\n--- 修改学生信息 ---")
    student_id = input("请输入要修改的学生学号: ").strip()
    
    student = system.get_student_by_id(student_id)
    if not student:
        print(f"错误：学号 {student_id} 不存在")
        return
    
    print("\n当前学生信息：")
    print(student)
    print("\n（直接回车表示不修改该字段）")
    
    name = input("请输入新姓名: ").strip()
    age_str = input("请输入新年龄: ").strip()
    score_str = input("请输入新成绩: ").strip()
    
    name = name if name else None
    age = int(age_str) if age_str else None
    score = float(score_str) if score_str else None
    
    if system.update_student(student_id, name, age, score):
        print("成功：学生信息修改成功")
    else:
        print("失败：学生信息修改失败")


def query_student_ui(system: StudentSystem):
    print("\n--- 查询学生 ---")
    print("1. 按学号查询")
    print("2. 按姓名模糊查询")
    print("3. 按成绩范围查询")
    print("4. 按年龄范围查询")
    
    choice = input("\n请选择查询方式 (1-4): ").strip()
    
    if choice == '1':
        student_id = input("请输入学号: ").strip()
        student = system.get_student_by_id(student_id)
        if student:
            print_students([student])
        else:
            print(f"未找到学号为 {student_id} 的学生")
            
    elif choice == '2':
        keyword = input("请输入姓名关键词: ").strip()
        students = system.search_by_name(keyword)
        print_students(students)
        print(f"共找到 {len(students)} 名学生")
        
    elif choice == '3':
        try:
            min_score = float(input("请输入最低分: ").strip())
            max_score = float(input("请输入最高分: ").strip())
            students = system.search_by_score_range(min_score, max_score)
            print_students(students)
            print(f"共找到 {len(students)} 名学生")
        except ValueError:
            print("错误：成绩必须是数字")
            
    elif choice == '4':
        try:
            min_age = int(input("请输入最小年龄: ").strip())
            max_age = int(input("请输入最大年龄: ").strip())
            students = system.search_by_age_range(min_age, max_age)
            print_students(students)
            print(f"共找到 {len(students)} 名学生")
        except ValueError:
            print("错误：年龄必须是整数")
    else:
        print("无效的选择")


def sort_student_ui(system: StudentSystem):
    print("\n--- 排序学生 ---")
    print("1. 按学号排序")
    print("2. 按姓名排序")
    print("3. 按年龄排序")
    print("4. 按成绩排序")
    
    choice = input("\n请选择排序字段 (1-4): ").strip()
    reverse_choice = input("是否降序排序？(y/n, 默认升序): ").strip().lower()
    
    key_map = {
        '1': 'student_id',
        '2': 'name',
        '3': 'age',
        '4': 'score'
    }
    
    if choice in key_map:
        reverse = reverse_choice == 'y'
        students = system.sort_students(key_map[choice], reverse)
        print_students(students)
    else:
        print("无效的选择")


def show_statistics_ui(system: StudentSystem):
    print("\n--- 统计信息 ---")
    stats = system.get_statistics()
    
    if stats['total'] == 0:
        print("暂无学生数据，无法统计")
        return
    
    print(f"学生总数: {stats['total']} 人")
    print(f"平均成绩: {stats['average_score']} 分")
    print(f"及格率: {stats['pass_rate']}%")
    print(f"最高分: {stats['max_score']} 分")
    print(f"最低分: {stats['min_score']} 分")


def switch_storage_ui(system: StudentSystem) -> StudentSystem:
    print("\n--- 切换数据存储方式 ---")
    print("当前可用存储方式：")
    print("1. JSON 文件 (students.json)")
    print("2. CSV 文件 (students.csv)")
    print("3. SQLite 数据库 (students.db)")
    
    choice = input("\n请选择存储方式 (1-3): ").strip()
    
    storage_map = {
        '1': (JSONStorage(), "JSON 文件"),
        '2': (CSVStorage(), "CSV 文件"),
        '3': (SQLiteStorage(), "SQLite 数据库")
    }
    
    if choice in storage_map:
        storage, storage_name = storage_map[choice]
        print(f"切换到 {storage_name}...")
        new_system = StudentSystem(storage)
        print(f"成功切换到 {storage_name}，已加载 {new_system.get_student_count()} 条数据")
        return new_system
    else:
        print("无效的选择，保持当前存储方式")
        return system


def main():
    print("欢迎使用学生管理系统！")
    print("默认使用 JSON 文件存储数据 (students.json)")
    
    system = StudentSystem()
    print(f"已加载 {system.get_student_count()} 条学生数据")
    
    while True:
        print_menu()
        choice = input("\n请输入选项 (0-8): ").strip()
        
        if choice == '0':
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
            print_students(students)
            print(f"共 {len(students)} 名学生")
            
        elif choice == '6':
            sort_student_ui(system)
            
        elif choice == '7':
            show_statistics_ui(system)
            
        elif choice == '8':
            system = switch_storage_ui(system)
            
        else:
            print("无效的选项，请重新输入")


if __name__ == "__main__":
    main()
