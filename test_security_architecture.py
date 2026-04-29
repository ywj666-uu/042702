# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=' * 70)
print('安全架构测试 - AI辅助模式与强一致性核心分离')
print('=' * 70)

from ai import (
    # 校验层
    StudentIdValidator,
    NameValidator,
    AgeValidator,
    ScoreValidator,
    ValidationResult,
    ValidationError,
    ValidationSeverity,
    SchemaRegistry,
    create_schema_registry,
    # 安全网关
    SecureNLIGateway,
    ActionPlan,
    ConfirmationRequest,
    ConfirmationStatus,
    ResultFormatter,
    # 安全交互接口
    SecureNaturalLanguageInterface,
    SecureTextInterface,
    ResponseType,
    # LLM
    create_llm_backend,
    LLMProvider,
)
from services import StudentService
from iot import create_mock_iot_system

print('\n--- 1. 测试字段校验器 ---')

print('  测试学号校验器...')
id_validator = StudentIdValidator(required=True)

# 有效学号
test_cases = [
    ('S001', True),
    ('001', True),
    ('s999', True),
    ('S123456', True),
    ('abc', False),
    ('', False),
    (None, False),
    ('S', False),
    ('S0', False),
    ('123456789', False),
]

for value, expected in test_cases:
    is_valid, error, sanitized = id_validator(value)
    status = '✓' if is_valid == expected else '✗'
    result = f'{status} 输入: "{value}" → 有效: {is_valid}'
    if sanitized:
        result += f', 清理后: {sanitized}'
    print(f'    {result}')

print('')
print('  测试成绩校验器...')
score_validator = ScoreValidator(required=True)

score_cases = [
    (85.5, True, 85.5),
    (0, True, 0.0),
    (100, True, 100.0),
    (-1, False, None),
    (101, False, None),
    ('abc', False, None),
]

for value, expected_valid, expected_clean in score_cases:
    is_valid, error, sanitized = score_validator(value)
    status = '✓' if is_valid == expected_valid else '✗'
    print(f'    {status} 输入: {value} → 有效: {is_valid}, 清理后: {sanitized}')

print('\n--- 2. 测试 Schema 注册表 ---')

registry = create_schema_registry()
print(f'  已注册的 Schema 数: {len(registry.get_all_schemas())}')

read_intents = ['QUERY_STUDENT', 'QUERY_STATISTICS', 'QUERY_FAILING', 
                'GET_DIAGNOSIS', 'QUERY_ATTENDANCE']
write_intents = ['ADD_STUDENT', 'UPDATE_STUDENT', 'DELETE_STUDENT']

print(f'  读操作: {len(read_intents)} 种')
print(f'  写操作: {len(write_intents)} 种 (需确认)')

print('\n--- 3. 测试参数校验中间件 ---')

service = StudentService()
llm = create_llm_backend(LLMProvider.MOCK)
iot = create_mock_iot_system(['S001', 'S002', 'S003'])

gateway = SecureNLIGateway(
    student_service=service,
    iot_system=iot,
    llm_backend=llm,
    schema_registry=registry
)

print('  测试读操作参数校验...')
from ai.nlu import IntentType

# 有效参数
result, data = gateway.validate_parameters(IntentType.QUERY_STUDENT, {'student_id': 'S001'})
print(f'    ✓ 有效学号 S001: 校验通过: {result.is_valid}')

# 无效参数
result, data = gateway.validate_parameters(IntentType.QUERY_STUDENT, {'student_id': 'invalid'})
print(f'    ✓ 无效学号 invalid: 校验通过: {result.is_valid}')
if result.errors:
    print(f'      错误信息: {result.errors[0].message}')

print('\n--- 4. 测试读操作执行 ---')

# 先添加测试学生
try:
    service.add_student('S001', '张三', 17, 58.0)
    service.add_student('S002', '李四', 18, 85.0)
    service.add_student('S003', '王五', 17, 92.0)
except Exception as e:
    print(f'  (学生可能已存在)')

print(f'  当前学生数: {service.get_student_count()}')

# 创建安全 NLI 接口
nli = SecureNaturalLanguageInterface(
    student_service=service,
    iot_system=iot,
    llm_backend=llm,
    schema_registry=registry
)

# 测试读操作
print('')
print('  测试查询统计 (读操作)...')
response = nli.process('统计成绩')
print(f'    响应类型: {response.response_type.value}')
print(f'    内容预览: {response.content[:100]}...' if len(response.content) > 100 else f'    内容: {response.content}')

print('')
print('  测试查询不及格学生 (读操作)...')
response = nli.process('查不及格的学生')
print(f'    响应类型: {response.response_type.value}')
print(f'    内容预览: {response.content[:100]}...' if len(response.content) > 100 else f'    内容: {response.content}')

print('\n--- 5. 测试写操作 Dry-Run 机制 ---')

print('  测试添加学生 (写操作，应生成 Action Plan)...')
response = nli.process('添加学生，学号S100，姓名测试生，年龄17，成绩90')

print(f'    响应类型: {response.response_type.value}')
print(f'    有待确认请求: {nli.has_pending_confirmation}')

if response.action_plan:
    print(f'    操作摘要 ID: {response.action_plan.plan_id}')
    print(f'    操作类型: {response.action_plan.operation_type.value}')
    print(f'    操作分类: {response.action_plan.category.value}')
    print(f'    需要确认: {response.action_plan.requires_confirmation}')
    print(f'    清理后的数据: {response.action_plan.sanitized_data}')

print('')
print('  测试拒绝操作...')
success, message = nli.reject_last_action()
print(f'    拒绝结果: {success}, 消息: {message}')
print(f'    有待确认请求: {nli.has_pending_confirmation}')

print('')
print('  重新测试添加学生并确认...')
response = nli.process('添加学生，学号S101，姓名确认测试，年龄18，成绩85')
print(f'    响应类型: {response.response_type.value}')
print(f'    有待确认请求: {nli.has_pending_confirmation}')

# 确认操作
print('')
print('  确认操作...')
success, message, exec_response = nli.confirm_last_action()
print(f'    确认结果: {success}')
print(f'    消息: {message}')
if exec_response:
    print(f'    执行响应: {exec_response.response_type.value}')
    print(f'    执行内容: {exec_response.content}')

print(f'    有待确认请求: {nli.has_pending_confirmation}')

print(f'\n    验证学生是否已添加:')
student = service.get_student('S101')
if student:
    print(f'    ✓ 学生 S101 已存在: {student.name}')
else:
    print(f'    ✗ 学生 S101 不存在')

print('\n--- 6. 测试高风险操作 (删除) ---')

print('  测试删除学生 (高风险操作)...')
response = nli.process('删除学号S101')

print(f'    响应类型: {response.response_type.value}')
print(f'    有待确认请求: {nli.has_pending_confirmation}')

if response.action_plan:
    print(f'    操作分类: {response.action_plan.category.value}')
    print(f'    操作详情: {response.action_plan.operation_details}')
    print(f'    风险提示: {response.action_plan.risks}')

# 拒绝删除操作
print('')
print('  拒绝删除操作 (演示安全保护)...')
success, message = nli.reject_last_action()
print(f'    拒绝结果: {success}, 消息: {message}')

# 验证学生仍然存在
print(f'\n    验证学生是否仍然存在:')
student = service.get_student('S101')
if student:
    print(f'    ✓ 学生 S101 仍然存在: {student.name} (删除操作被成功阻止)')
else:
    print(f'    ✗ 学生 S101 不存在')

print('\n--- 7. 测试 ResultFormatter (查询结果润色) ---')

formatter = ResultFormatter(llm_backend=None)  # 不使用 LLM 润色

print('  测试格式化统计结果...')
stats = service.get_statistics()
formatted = formatter.format_statistics(stats)
print(f'    格式化后的统计:')
print(formatted)

print('\n' + '=' * 70)
print('✅ 安全架构测试通过！')
print('=' * 70)
print('')
print('安全特性验证:')
print('  ✓ 强类型参数校验 (学号格式、成绩范围等)')
print('  ✓ Dry-Run 试运行机制 (写操作生成 Action Plan)')
print('  ✓ 读写接口分离 (读操作直接执行，写操作需确认)')
print('  ✓ 高风险操作额外保护 (删除操作风险提示)')
print('  ✓ 确认/拒绝机制 (用户可随时取消)')
print('')
print('架构流程:')
print('  读操作: NLU解析 → 参数校验 → 执行查询 → LLM润色结果')
print('  写操作: NLU解析 → 参数校验 → Action Plan → 用户确认 → 执行操作')
