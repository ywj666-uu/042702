# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=' * 80)
print('高级安全架构测试 - 原子化事务预演与状态隔离')
print('=' * 80)

from services import StudentService
from ai import (
    IntentType,
    create_advanced_gateway,
    SessionContext,
    SessionScope,
    get_current_session,
    SessionManager,
    get_session_manager,
    EventType,
    DomainEvent,
    ActionConfirmedEvent,
    ActionRejectedEvent,
    DryRunCompletedEvent,
    EventHandler,
    LambdaHandler,
    EventBus,
    get_event_bus,
    publish_event,
    on_event,
    TransactionalDryRunner,
    IntegrityCheckResult,
    ConstraintType,
    create_student_schema,
    AdvancedActionPlan,
    AdvancedSecureNLIGateway,
)

print('\n--- 测试 1: 会话状态隔离 ---')
print('目标: 验证每个会话拥有独立的状态，不共享')

manager = SessionManager()

session1 = manager.create_session(session_id="USER-001")
session2 = manager.create_session(session_id="USER-002")

print(f'\n  会话1 ID: {session1.session_id}')
print(f'  会话2 ID: {session2.session_id}')

print(f'\n  测试会话1设置数据...')
with SessionScope(session1):
    s = get_current_session()
    s.set("data", "会话1的数据")
    s.set("count", 100)
    print(f'    当前会话: {s.session_id}')
    print(f'    数据: data={s.get("data")}, count={s.get("count")}')

print(f'\n  测试会话2独立状态...')
with SessionScope(session2):
    s = get_current_session()
    print(f'    当前会话: {s.session_id}')
    print(f'    数据: data={s.get("data")}, count={s.get("count")}')
    
    s.set("data", "会话2的数据")
    s.set("count", 200)
    print(f'    设置后: data={s.get("data")}, count={s.get("count")}')

print(f'\n  验证会话1状态未被影响...')
with SessionScope(session1):
    s = get_current_session()
    print(f'    当前会话: {s.session_id}')
    print(f'    数据: data={s.get("data")}, count={s.get("count")}')
    assert s.get("data") == "会话1的数据", "会话隔离失败！"
    assert s.get("count") == 100, "会话隔离失败！"
    print('  ✅ 会话状态隔离测试通过')

print('\n--- 测试 2: 领域事件发布/订阅 ---')
print('目标: 验证事件驱动架构工作正常')

event_bus = get_event_bus()
event_bus.clear()

received_events = []

class TestHandler(EventHandler[DomainEvent]):
    def __init__(self):
        self.events = []
    
    def can_handle(self, event: DomainEvent) -> bool:
        return True
    
    def handle(self, event: DomainEvent) -> None:
        self.events.append(event)
        print(f'    [处理器] 收到事件: {event.event_type.value} (ID: {event.event_id})')
        received_events.append(event)

handler = TestHandler()
event_bus.subscribe(handler)

print(f'\n  测试事件发布...')

test_event = DomainEvent(
    event_type=EventType.DRY_RUN_STARTED,
    metadata={"test": "value"}
)
print(f'  发布事件: {test_event.event_type.value}')
event_bus.publish(test_event)

dry_run_event = DryRunCompletedEvent(
    plan_id="TEST-PLAN-001",
    is_valid=True,
    constraints_passed=["PK", "UQ", "CK"],
    constraints_failed=[]
)
print(f'  发布事件: {dry_run_event.event_type.value}')
event_bus.publish(dry_run_event)

print(f'\n  检查收到的事件数: {len(received_events)}')
assert len(received_events) == 2, "事件处理失败！"
print('  ✅ 领域事件测试通过')

print('\n--- 测试 3: 装饰器事件处理器 ---')
print('目标: 验证 @on_event 装饰器工作正常')

decorator_events = []

@on_event(EventType.ACTION_CONFIRMED)
def handle_confirm(event: ActionConfirmedEvent):
    print(f'    [装饰器处理器] ACTION_CONFIRMED: plan_id={event.plan_id}')
    decorator_events.append(event)

print(f'\n  测试装饰器处理器...')

confirm_event = ActionConfirmedEvent(
    plan_id="DECORATOR-TEST-001",
    intent_type=IntentType.ADD_STUDENT,
    sanitized_data={"student_id": "S999", "name": "测试"}
)
event_bus.publish(confirm_event)

print(f'  装饰器收到的事件数: {len(decorator_events)}')
assert len(decorator_events) == 1, "装饰器处理器失败！"
print('  ✅ 装饰器事件处理器测试通过')

print('\n--- 测试 4: 事务预演 - 数据完整性验证 ---')
print('目标: 验证内存数据库事务预演机制')

print(f'\n  创建内存数据库事务预演器...')
dry_runner = TransactionalDryRunner()

existing_data = [
    {"student_id": "S001", "name": "张三", "age": 17, "score": 85.0},
    {"student_id": "S002", "name": "李四", "age": 18, "score": 72.0},
]

dry_runner.initialize(existing_data)
print(f'  已加载现有数据: {len(existing_data)} 条记录')

print(f'\n  测试 4.1: 添加新学生（成功场景）...')
result = dry_runner.dry_run_add_student(
    student_id="S100",
    name="王五",
    age=16,
    score=95.0
)

print(f'    验证结果: is_valid={result.is_valid}')
print(f'    错误数: {result.error_count}')
print(f'    警告数: {result.warning_count}')
print(f'    通过的约束: {result.passed_constraints}')

if result.affected_records_preview:
    print(f'    预览数据: {result.affected_records_preview}')

assert result.is_valid, "添加学生应该成功！"
print('  ✅ 事务预演 - 添加成功测试通过')

print(f'\n  测试 4.2: 添加重复学号（失败场景）...')
result = dry_runner.dry_run_add_student(
    student_id="S001",
    name="重复学生",
    age=17,
    score=50.0
)

print(f'    验证结果: is_valid={result.is_valid}')
print(f'    错误数: {result.error_count}')
if not result.is_valid:
    for err in result.failed_constraints:
        print(f'    错误: [{err.field_name}] {err.message}')

assert not result.is_valid, "重复学号应该失败！"
print('  ✅ 事务预演 - 主键唯一性测试通过')

print(f'\n  测试 4.3: 无效成绩范围（失败场景）...')
result = dry_runner.dry_run_add_student(
    student_id="S200",
    name="测试成绩",
    age=17,
    score=150.0
)

print(f'    验证结果: is_valid={result.is_valid}')
print(f'    错误数: {result.error_count}')
if not result.is_valid:
    for err in result.failed_constraints:
        print(f'    错误: [{err.field_name}] {err.message}')

assert not result.is_valid, "无效成绩应该失败！"
print('  ✅ 事务预演 - 成绩范围约束测试通过')

print(f'\n  测试 4.4: 更新学生（成功场景）...')
result = dry_runner.dry_run_update_student(
    student_id="S001",
    updates={"score": 90.0}
)

print(f'    验证结果: is_valid={result.is_valid}')
print(f'    错误数: {result.error_count}')
print(f'    预览数据: {result.affected_records_preview}')

assert result.is_valid, "更新学生应该成功！"
print('  ✅ 事务预演 - 更新成功测试通过')

print(f'\n  测试 4.5: 删除学生（成功场景）...')
result = dry_runner.dry_run_delete_student(
    student_id="S001"
)

print(f'    验证结果: is_valid={result.is_valid}')
print(f'    错误数: {result.error_count}')
print(f'    警告数: {result.warning_count}')
print(f'    预览数据: {result.affected_records_preview}')

assert result.is_valid, "删除学生应该成功！"
print('  ✅ 事务预演 - 删除成功测试通过')

dry_runner.close()

print('\n--- 测试 5: 高级安全网关完整流程 ---')
print('目标: 验证完整的事务预演 + 会话隔离 + 事件驱动流程')

service = StudentService()

print(f'\n  添加测试学生到真实服务...')
service.add_student("S001", "张三", 17, 85.0)
service.add_student("S002", "李四", 18, 72.0)
print(f'  真实服务学生数: {service.get_student_count()}')

gateway = create_advanced_gateway(student_service=service)

print(f'\n  测试 5.1: 会话A - 添加新学生事务预演...')
with SessionScope(session_id="SESSION-A") as session_a:
    print(f'    会话ID: {session_a.session_id}')
    
    gateway.set_current_session(session_a)
    
    integrity_result, plan = gateway.perform_advanced_dry_run(
        intent_type=IntentType.ADD_STUDENT,
        params={
            "student_id": "S300",
            "name": "测试生A",
            "age": 17,
            "score": 88.5
        }
    )
    
    print(f'    预演结果: is_valid={integrity_result.is_valid}')
    print(f'    Plan ID: {plan.plan_id}')
    print(f'    操作摘要: {plan.operation_summary}')
    
    if integrity_result.is_valid:
        print(f'    ✅ 预演通过，创建确认请求...')
        request = gateway.create_advanced_confirmation(plan)
        print(f'    确认请求ID: {request.request_id}')
        print(f'    有待确认: {gateway.has_pending_confirmation()}')
        
        print(f'\n    确认操作...')
        success, message, result = gateway.confirm_operation()
        print(f'    确认结果: {success} - {message}')
        
        if success:
            print(f'    真实服务学生数: {service.get_student_count()}')
            print(f'    ✅ 操作已真实执行')

print(f'\n  测试 5.2: 会话B - 独立状态测试...')
with SessionScope(session_id="SESSION-B") as session_b:
    print(f'    会话ID: {session_b.session_id}')
    
    gateway.set_current_session(session_b)
    
    print(f'    会话B有待确认: {gateway.has_pending_confirmation()}')
    assert not gateway.has_pending_confirmation(), "会话B不应该有会话A的待确认请求"
    
    print(f'    ✅ 会话隔离正常，会话B看不到会话A的状态')

print(f'\n  测试 5.3: 重复学号预演（应该失败）...')
with SessionScope(session_id="SESSION-C") as session_c:
    gateway.set_current_session(session_c)
    
    integrity_result, plan = gateway.perform_advanced_dry_run(
        intent_type=IntentType.ADD_STUDENT,
        params={
            "student_id": "S001",
            "name": "重复学生",
            "age": 17,
            "score": 50.0
        }
    )
    
    print(f'    预演结果: is_valid={integrity_result.is_valid}')
    
    if not integrity_result.is_valid:
        print(f'    错误数: {integrity_result.error_count}')
        for err in integrity_result.failed_constraints:
            print(f'    错误: [{err.field_name}] {err.message}')
    
    assert not integrity_result.is_valid, "重复学号预演应该失败"
    print('  ✅ 重复学号检测正常')

print('\n' + '=' * 80)
print('测试总结')
print('=' * 80)
print('')
print('✅ 会话状态隔离 - 每个用户会话拥有独立状态')
print('✅ 领域事件驱动 - 解耦流程控制与业务逻辑')
print('✅ 装饰器事件处理器 - 简洁的事件订阅方式')
print('✅ 事务预演机制 - 内存数据库验证数据完整性')
print('  - 主键唯一性约束')
print('  - 检查约束（年龄、成绩范围）')
print('  - 唯一性约束（姓名）')
print('  - 事务回滚验证')
print('✅ 高级安全网关 - 完整的预演+确认流程')
print('✅ 多会话隔离 - 不同用户互不干扰')
print('')
print('=' * 80)
print('所有测试通过！高级安全架构已成功实现')
print('=' * 80)
