# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=' * 60)
print('自然语言交互综合测试')
print('=' * 60)

from ai import (
    create_llm_backend, LLMProvider,
    SimpleNLUEngine, IntentType,
    NaturalLanguageInterface, AITutor, DiagnosisCategory
)
from services import StudentService
from iot import create_mock_iot_system

service = StudentService()

test_students = [
    ('S001', '张三', 17, 58.0),
    ('S002', '李四', 18, 85.0),
    ('S003', '王五', 17, 92.0),
    ('S004', '赵六', 16, 72.0),
    ('S005', '钱七', 18, 45.0),
]

for sid, name, age, score in test_students:
    try:
        service.add_student(sid, name, age, score)
    except:
        pass

print(f'\n测试数据: {service.get_student_count()} 名学生')

llm = create_llm_backend(LLMProvider.MOCK)
iot = create_mock_iot_system(['S001', 'S002', 'S003'])

print('\n--- NLU 意图识别测试 ---')
nlu = SimpleNLUEngine()

test_cases = [
    '帮我查不及格的学生',
    '统计班级成绩',
    '添加学生学号S999姓名测试',
    '给S001生成学习诊断',
    '查询S002的考勤',
    '显示菜单',
    '张三的成绩是多少',
    '删除学号S001',
]

for query in test_cases:
    result = nlu.parse(query)
    print(f'"{query}" → {result.intent_type.value}')

print('\n--- 完整 NLI 交互测试 ---')
nli = NaturalLanguageInterface(service, iot, llm)

interactions = [
    '统计成绩',
    '查不及格的学生',
    '查询学号S001的信息',
    '显示菜单',
]

for query in interactions:
    print(f'\n👤 用户: "{query}"')
    response = nli.process(query, use_llm=False)
    print(f'🤖 AI: [{response.response_type.value}]')
    print(response.content[:300] + '...' if len(response.content) > 300 else response.content)

print('\n--- AI 辅导员诊断测试 ---')
tutor = AITutor(service, llm)
diagnosis = tutor.generate_diagnosis('S001', category=DiagnosisCategory.COMPREHENSIVE, use_llm=False)

print(f'诊断报告 - {diagnosis.student_name} ({diagnosis.student_id})')
print(f'优势: {diagnosis.strengths}')
print(f'不足: {diagnosis.weaknesses}')
print(f'建议数: {len(diagnosis.advices)}')

print('\n--- IoT 考勤测试 ---')
report = iot.generate_attendance_report('S001')
print(f'考勤报告预览: {len(report)} 字符')

print('\n' + '=' * 60)
print('✅ 综合测试通过！')
print('=' * 60)
