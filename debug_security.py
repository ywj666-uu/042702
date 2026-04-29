# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=' * 70)
print('安全架构调试')
print('=' * 70)

from ai import (
    SimpleNLUEngine,
    IntentType,
    StudentIdValidator,
    NameValidator,
    ScoreValidator,
    AddStudentValidator,
    SchemaRegistry,
    create_schema_registry,
    SecureNLIGateway,
    ActionPlan,
    SecureNaturalLanguageInterface,
    ResponseType,
    MockLLMBackend,
    create_llm_backend,
    LLMProvider,
)
from services import StudentService
from iot import create_mock_iot_system

print('\n--- 1. 测试 NLU 意图解析 ---')

nlu = SimpleNLUEngine()

test_inputs = [
    "添加学生，学号S100，姓名测试生，年龄17，成绩90",
    "删除学号S101",
    "修改学号S001的成绩为85",
    "查不及格的学生",
    "统计成绩",
]

for user_input in test_inputs:
    print(f'\n  输入: "{user_input}"')
    result = nlu.parse(user_input)
    print(f'    意图: {result.intent_type.value}')
    print(f'    置信度: {result.confidence}')
    print(f'    实体数: {len(result.entities)}')
    for entity in result.entities:
        print(f'      - {entity.entity_type.value}: {entity.value} (text: {entity.text})')
    print(f'    执行参数: {result.execution_params}')

print('\n--- 2. 测试参数校验 ---')

print('\n  测试 AddStudentValidator...')
validator = AddStudentValidator()

# 有效参数
valid_params = {
    'student_id': 'S100',
    'name': '测试生',
    'age': 17,
    'score': 90
}
result = validator.validate(valid_params)
print(f'    有效参数校验: is_valid={result.is_valid}')
print(f'    清理后的数据: {result.sanitized_data}')

# 无效参数 - 缺少必填字段
invalid_params = {
    'age': 17,
    'score': 90
}
result = validator.validate(invalid_params)
print(f'\n    缺少必填字段校验: is_valid={result.is_valid}')
if result.errors:
    for e in result.errors:
        print(f'      错误: {e.message}')

# 无效参数 - 无效学号格式
invalid_params2 = {
    'student_id': 'invalid',
    'name': '测试生'
}
result = validator.validate(invalid_params2)
print(f'\n    无效学号校验: is_valid={result.is_valid}')
if result.errors:
    for e in result.errors:
        print(f'      错误: {e.message}')

print('\n--- 3. 测试 Schema 注册表 ---')

registry = create_schema_registry()
schemas = registry.get_all_schemas()
print(f'  已注册的 Schema 数: {len(schemas)}')

for intent_type, schema in schemas.items():
    is_write = registry.is_write_operation(intent_type)
    needs_confirm = registry.requires_confirmation(intent_type)
    print(f'    {intent_type.value}: write={is_write}, confirm={needs_confirm}, type={schema.operation_type.value}')

print('\n--- 4. 测试 SecureNLIGateway ---')

service = StudentService()
llm = create_llm_backend(LLMProvider.MOCK)
iot = create_mock_iot_system(['S001', 'S002', 'S003'])

gateway = SecureNLIGateway(
    student_service=service,
    iot_system=iot,
    llm_backend=llm,
    schema_registry=registry
)

# 添加测试学生
print('\n  添加测试学生...')
try:
    service.add_student('S001', '张三', 17, 58.0)
    service.add_student('S002', '李四', 18, 85.0)
    service.add_student('S003', '王五', 17, 92.0)
    print(f'    已添加学生数: {service.get_student_count()}')
except Exception as e:
    print(f'    (可能已存在) 错误: {e}')

print('\n  测试参数校验中间件...')

# 读操作参数校验
result, data = gateway.validate_parameters(IntentType.QUERY_STUDENT, {'student_id': 'S001'})
print(f'    QUERY_STUDENT S001: valid={result.is_valid}, data={data}')

# 写操作参数校验
result, data = gateway.validate_parameters(IntentType.ADD_STUDENT, {
    'student_id': 'S100',
    'name': '测试生',
    'age': 17,
    'score': 90
})
print(f'    ADD_STUDENT S100: valid={result.is_valid}, data={data}')

print('\n  测试创建 Action Plan...')

plan = gateway.create_action_plan(
    intent_type=IntentType.ADD_STUDENT,
    params={'student_id': 'S100', 'name': '测试生', 'age': 17, 'score': 90},
    sanitized_data={'student_id': 'S100', 'name': '测试生', 'age': 17, 'score': 90.0},
    validation_result=result
)

print(f'    Plan ID: {plan.plan_id}')
print(f'    操作类型: {plan.operation_type.value}')
print(f'    操作分类: {plan.category.value}')
print(f'    操作摘要: {plan.operation_summary}')
print(f'    需要确认: {plan.requires_confirmation}')
print(f'    风险提示: {plan.risks}')

print('\n  测试 Action Plan Markdown 输出:')
print(plan.to_markdown())

print('\n--- 5. 测试确认请求机制 ---')

request = gateway.create_confirmation_request(plan=plan)

print(f'    请求 ID: {request.request_id}')
print(f'    状态: {request.status.value}')
print(f'    有待确认请求: {gateway.has_pending_confirmation()}')

print('\n  测试拒绝操作...')
success, message = gateway.reject_last_request()
print(f'    拒绝结果: {success}, 消息: {message}')
print(f'    有待确认请求: {gateway.has_pending_confirmation()}')

print('\n--- 6. 测试完整的读写分离流程 ---')

nli = SecureNaturalLanguageInterface(
    student_service=service,
    iot_system=iot,
    llm_backend=llm,
    schema_registry=registry
)

print('\n  测试读操作 (直接执行)...')
print('  输入: "统计成绩"')

# 先手动检查 NLU 解析
intent_result = nlu.parse('统计成绩')
print(f'    NLU 解析结果: intent={intent_result.intent_type.value}')

# 检查是否在 READ_INTENTS 中
print(f'    在 READ_INTENTS 中: {intent_result.intent_type in nli.READ_INTENTS}')

# 执行处理
response = nli.process('统计成绩')
print(f'    响应类型: {response.response_type.value}')
print(f'    内容: {response.content[:200]}...' if len(response.content) > 200 else f'    内容: {response.content}')

print('\n  测试写操作 (需要确认)...')
print('  输入: "添加学生，学号S200，姓名赵六，年龄18，成绩88"')

# 手动检查 NLU 解析
test_input = '添加学生，学号S200，姓名赵六，年龄18，成绩88'
intent_result = nlu.parse(test_input)
print(f'    NLU 解析结果: intent={intent_result.intent_type.value}')
print(f'    执行参数: {intent_result.execution_params}')
print(f'    在 WRITE_INTENTS 中: {intent_result.intent_type in nli.WRITE_INTENTS}')

# 执行处理
response = nli.process(test_input)
print(f'    响应类型: {response.response_type.value}')
print(f'    有待确认: {nli.has_pending_confirmation}')

if response.action_plan:
    print(f'    Action Plan ID: {response.action_plan.plan_id}')
    print(f'    操作摘要: {response.action_plan.operation_summary}')

if response.confirmation_request:
    print(f'    确认请求状态: {response.confirmation_request.status.value}')

print(f'\n    响应内容:')
print(response.content)

print('\n--- 调试完成 ---')
print('=' * 70)
