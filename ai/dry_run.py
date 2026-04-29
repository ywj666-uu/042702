# -*- coding: utf-8 -*-
"""
事务预演与数据完整性验证模块

实现：
1. 内存数据库事务预演 - 使用 SQLite 内存数据库模拟真实操作
2. 数据完整性验证 - Schema约束、唯一性索引、外键关联
3. 事务回滚机制 - 不提交真实数据

将"试运行"从单纯的UI预览升级为真正的"数据完整性安检"。
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Tuple, Type
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import sqlite3
import threading
import uuid
import copy
import logging


logger = logging.getLogger(__name__)


class ConstraintType(Enum):
    """约束类型"""
    PRIMARY_KEY = "primary_key"
    UNIQUE = "unique"
    FOREIGN_KEY = "foreign_key"
    CHECK = "check"
    NOT_NULL = "not_null"
    TYPE = "type"
    RANGE = "range"


@dataclass
class ConstraintViolation:
    """约束违规信息"""
    
    constraint_type: ConstraintType
    constraint_name: str
    field_name: str
    value: Any
    message: str
    severity: str = "error"  # error, warning, info
    suggestion: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "constraint_type": self.constraint_type.value,
            "constraint_name": self.constraint_name,
            "field_name": self.field_name,
            "value": self.value,
            "message": self.message,
            "severity": self.severity,
            "suggestion": self.suggestion,
        }


@dataclass
class IntegrityCheckResult:
    """完整性检查结果"""
    
    is_valid: bool = True
    plan_id: str = ""
    
    passed_constraints: List[str] = field(default_factory=list)
    failed_constraints: List[ConstraintViolation] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    
    affected_records_preview: List[Dict[str, Any]] = field(default_factory=list)
    
    execution_plan: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "plan_id": self.plan_id,
            "passed_constraints": self.passed_constraints.copy(),
            "failed_constraints": [v.to_dict() for v in self.failed_constraints],
            "warnings": self.warnings.copy(),
            "affected_records_preview": self.affected_records_preview.copy(),
            "execution_plan": self.execution_plan.copy(),
        }
    
    @property
    def error_count(self) -> int:
        return len([v for v in self.failed_constraints if v.severity == "error"])
    
    @property
    def warning_count(self) -> int:
        return len(self.warnings) + len([v for v in self.failed_constraints if v.severity == "warning"])
    
    def add_error(self, violation: ConstraintViolation):
        self.failed_constraints.append(violation)
        self.is_valid = False
    
    def add_warning(self, message: str):
        self.warnings.append(message)
    
    def get_error_messages(self) -> List[str]:
        return [
            f"[{v.field_name}] {v.message}"
            for v in self.failed_constraints
            if v.severity == "error"
        ]


class TableSchema:
    """
    表结构定义
    
    定义表的结构、约束和索引
    """
    
    def __init__(self, table_name: str):
        self.table_name = table_name
        self._columns: Dict[str, Dict[str, Any]] = {}
        self._constraints: Dict[str, Dict[str, Any]] = {}
        self._indexes: Dict[str, Dict[str, Any]] = {}
    
    def add_column(self, 
                   name: str, 
                   sql_type: str,
                   not_null: bool = False,
                   primary_key: bool = False,
                   unique: bool = False,
                   check: Optional[str] = None,
                   default: Any = None):
        """添加列定义"""
        self._columns[name] = {
            "sql_type": sql_type,
            "not_null": not_null,
            "primary_key": primary_key,
            "unique": unique,
            "check": check,
            "default": default,
        }
        
        if primary_key:
            self._constraints[f"pk_{self.table_name}_{name}"] = {
                "type": ConstraintType.PRIMARY_KEY,
                "columns": [name],
            }
        
        if unique:
            self._constraints[f"uq_{self.table_name}_{name}"] = {
                "type": ConstraintType.UNIQUE,
                "columns": [name],
            }
        
        if not_null:
            self._constraints[f"nn_{self.table_name}_{name}"] = {
                "type": ConstraintType.NOT_NULL,
                "columns": [name],
            }
    
    def add_unique_constraint(self, name: str, columns: List[str]):
        """添加唯一约束（多列）"""
        self._constraints[name] = {
            "type": ConstraintType.UNIQUE,
            "columns": columns,
        }
    
    def add_foreign_key(self, 
                        name: str, 
                        columns: List[str],
                        ref_table: str,
                        ref_columns: List[str]):
        """添加外键约束"""
        self._constraints[name] = {
            "type": ConstraintType.FOREIGN_KEY,
            "columns": columns,
            "ref_table": ref_table,
            "ref_columns": ref_columns,
        }
    
    def add_check_constraint(self, name: str, expression: str, columns: List[str]):
        """添加检查约束"""
        self._constraints[name] = {
            "type": ConstraintType.CHECK,
            "expression": expression,
            "columns": columns,
        }
    
    def get_create_sql(self) -> str:
        """生成 CREATE TABLE SQL"""
        column_defs = []
        
        for name, col in self._columns.items():
            def_parts = [name, col["sql_type"]]
            
            if col["primary_key"]:
                def_parts.append("PRIMARY KEY")
            if col["not_null"] and not col["primary_key"]:
                def_parts.append("NOT NULL")
            if col["unique"] and not col["primary_key"]:
                def_parts.append("UNIQUE")
            if col["default"] is not None:
                def_parts.append(f"DEFAULT {col['default']}")
            
            column_defs.append(" ".join(def_parts))
        
        for name, const in self._constraints.items():
            if const["type"] == ConstraintType.UNIQUE and len(const["columns"]) > 1:
                cols = ", ".join(const["columns"])
                column_defs.append(f"CONSTRAINT {name} UNIQUE ({cols})")
            
            elif const["type"] == ConstraintType.FOREIGN_KEY:
                cols = ", ".join(const["columns"])
                ref_cols = ", ".join(const["ref_columns"])
                column_defs.append(
                    f"CONSTRAINT {name} FOREIGN KEY ({cols}) "
                    f"REFERENCES {const['ref_table']}({ref_cols})"
                )
            
            elif const["type"] == ConstraintType.CHECK:
                column_defs.append(f"CONSTRAINT {name} CHECK ({const['expression']})")
        
        return f"CREATE TABLE {self.table_name} (\n    " + ",\n    ".join(column_defs) + "\n)"
    
    def get_columns(self) -> List[str]:
        """获取所有列名"""
        return list(self._columns.keys())
    
    def validate_data(self, data: Dict[str, Any]) -> List[ConstraintViolation]:
        """
        验证数据是否符合表结构
        
        这是预验证，不涉及数据库
        """
        violations = []
        
        for col_name, col_def in self._columns.items():
            value = data.get(col_name)
            
            if col_def["not_null"] and value is None:
                violations.append(ConstraintViolation(
                    constraint_type=ConstraintType.NOT_NULL,
                    constraint_name=f"nn_{self.table_name}_{col_name}",
                    field_name=col_name,
                    value=value,
                    message=f"字段 '{col_name}' 不能为空",
                    severity="error"
                ))
        
        return violations


def create_student_schema() -> TableSchema:
    """
    创建学生表结构定义
    
    这是业务 Schema 的定义，用于数据完整性验证
    """
    schema = TableSchema("students")
    
    schema.add_column(
        "student_id", 
        "VARCHAR(20)", 
        primary_key=True,
        not_null=True
    )
    
    schema.add_column(
        "name", 
        "VARCHAR(50)", 
        not_null=True
    )
    
    schema.add_column(
        "age", 
        "INTEGER", 
        not_null=False
    )
    
    schema.add_column(
        "score", 
        "REAL", 
        not_null=False
    )
    
    schema.add_column(
        "created_at", 
        "TIMESTAMP", 
        not_null=False,
        default="CURRENT_TIMESTAMP"
    )
    
    schema.add_column(
        "updated_at", 
        "TIMESTAMP", 
        not_null=False
    )
    
    schema.add_check_constraint(
        "ck_student_age",
        "age >= 6 AND age <= 100 OR age IS NULL",
        ["age"]
    )
    
    schema.add_check_constraint(
        "ck_student_score",
        "score >= 0 AND score <= 100 OR score IS NULL",
        ["score"]
    )
    
    schema.add_unique_constraint(
        "uq_student_name",
        ["name"]
    )
    
    return schema


class InMemoryDatabase:
    """
    内存数据库
    
    使用 SQLite :memory: 数据库进行事务预演
    支持：
    - 创建表结构
    - 执行 SQL 操作
    - 事务回滚
    - 查询验证结果
    """
    
    def __init__(self):
        self._connection: Optional[sqlite3.Connection] = None
        self._schemas: Dict[str, TableSchema] = {}
        self._lock = threading.RLock()
    
    def connect(self) -> 'InMemoryDatabase':
        """连接到内存数据库"""
        with self._lock:
            if self._connection is None:
                self._connection = sqlite3.connect(':memory:')
                self._connection.execute("PRAGMA foreign_keys = ON")
                logger.debug("Connected to in-memory database")
        
        return self
    
    def close(self) -> None:
        """关闭连接"""
        with self._lock:
            if self._connection:
                self._connection.close()
                self._connection = None
                logger.debug("Closed in-memory database")
    
    def create_table(self, schema: TableSchema) -> bool:
        """
        创建表
        
        Args:
            schema: 表结构定义
            
        Returns:
            bool: 是否成功
        """
        with self._lock:
            if self._connection is None:
                self.connect()
            
            try:
                sql = schema.get_create_sql()
                logger.debug(f"Creating table: {sql}")
                self._connection.execute(sql)
                self._schemas[schema.table_name] = schema
                return True
            except Exception as e:
                logger.error(f"Error creating table: {e}")
                return False
    
    def begin_transaction(self) -> bool:
        """开始事务"""
        with self._lock:
            try:
                self._connection.execute("BEGIN TRANSACTION")
                logger.debug("Transaction started")
                return True
            except Exception as e:
                logger.error(f"Error beginning transaction: {e}")
                return False
    
    def commit(self) -> bool:
        """提交事务"""
        with self._lock:
            try:
                self._connection.commit()
                logger.debug("Transaction committed")
                return True
            except Exception as e:
                logger.error(f"Error committing: {e}")
                return False
    
    def rollback(self) -> bool:
        """回滚事务"""
        with self._lock:
            try:
                self._connection.rollback()
                logger.debug("Transaction rolled back")
                return True
            except Exception as e:
                logger.error(f"Error rolling back: {e}")
                return False
    
    def execute(self, sql: str, params: Optional[Tuple] = None) -> Tuple[bool, Optional[str]]:
        """
        执行 SQL 语句
        
        Args:
            sql: SQL 语句
            params: 参数
            
        Returns:
            Tuple[bool, Optional[str]]: (是否成功, 错误信息)
        """
        with self._lock:
            try:
                if params:
                    self._connection.execute(sql, params)
                else:
                    self._connection.execute(sql)
                logger.debug(f"Executed SQL: {sql[:100]}")
                return True, None
            except sqlite3.IntegrityError as e:
                logger.warning(f"Integrity error: {e}")
                return False, str(e)
            except Exception as e:
                logger.error(f"SQL error: {e}")
                return False, str(e)
    
    def query(self, sql: str, params: Optional[Tuple] = None) -> List[Dict[str, Any]]:
        """
        执行查询
        
        Args:
            sql: SELECT 语句
            params: 参数
            
        Returns:
            List[Dict]: 查询结果
        """
        with self._lock:
            try:
                cursor = self._connection.cursor()
                cursor.row_factory = sqlite3.Row
                
                if params:
                    cursor.execute(sql, params)
                else:
                    cursor.execute(sql)
                
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
            except Exception as e:
                logger.error(f"Query error: {e}")
                return []
    
    def load_existing_data(self, table_name: str, data: List[Dict[str, Any]]) -> int:
        """
        加载现有数据到内存数据库
        
        用于模拟真实数据库状态进行完整性验证
        """
        with self._lock:
            if table_name not in self._schemas:
                logger.error(f"Table {table_name} not found in schema")
                return 0
            
            schema = self._schemas[table_name]
            columns = schema.get_columns()
            
            count = 0
            for row in data:
                filtered_row = {k: v for k, v in row.items() if k in columns}
                
                cols = ", ".join(filtered_row.keys())
                placeholders = ", ".join(["?" for _ in filtered_row])
                values = tuple(filtered_row.values())
                
                sql = f"INSERT INTO {table_name} ({cols}) VALUES ({placeholders})"
                success, _ = self.execute(sql, values)
                
                if success:
                    count += 1
            
            logger.debug(f"Loaded {count} rows into {table_name}")
            return count
    
    def get_table_count(self, table_name: str) -> int:
        """获取表记录数"""
        result = self.query(f"SELECT COUNT(*) as cnt FROM {table_name}")
        return result[0]["cnt"] if result else 0


class TransactionalDryRunner:
    """
    事务预演执行器
    
    使用内存数据库进行真实的数据操作预演：
    1. 创建内存数据库结构（与真实数据库一致）
    2. 加载现有数据（模拟真实状态）
    3. 执行拟操作（INSERT/UPDATE/DELETE）
    4. 验证约束（唯一性、外键、检查约束）
    5. 回滚事务（不影响真实数据）
    """
    
    def __init__(self):
        self._db: Optional[InMemoryDatabase] = None
        self._student_schema: Optional[TableSchema] = None
        self._existing_data: List[Dict[str, Any]] = []
    
    def initialize(self, existing_students: Optional[List[Dict[str, Any]]] = None) -> 'TransactionalDryRunner':
        """
        初始化预演环境
        
        Args:
            existing_students: 现有学生数据（用于模拟真实数据库状态）
        """
        self._db = InMemoryDatabase()
        self._db.connect()
        
        self._student_schema = create_student_schema()
        self._db.create_table(self._student_schema)
        
        if existing_students:
            self._existing_data = copy.deepcopy(existing_students)
            self._db.load_existing_data("students", self._existing_data)
        
        logger.debug(f"TransactionalDryRunner initialized with {len(self._existing_data)} existing students")
        return self
    
    def dry_run_add_student(self, 
                            student_id: str,
                            name: str,
                            age: Optional[int] = None,
                            score: Optional[float] = None) -> IntegrityCheckResult:
        """
        预演添加学生操作
        
        验证：
        - 主键唯一性（学号是否已存在）
        - 姓名唯一性
        - 年龄范围检查
        - 成绩范围检查
        """
        result = IntegrityCheckResult(
            plan_id=f"DRY-{uuid.uuid4().hex[:8].upper()}",
            is_valid=True
        )
        
        if self._db is None:
            self.initialize()
        
        result.execution_plan.append(f"准备执行: INSERT INTO students (student_id, name, age, score) VALUES ('{student_id}', '{name}', {age}, {score})")
        
        pre_violations = self._student_schema.validate_data({
            "student_id": student_id,
            "name": name,
            "age": age,
            "score": score
        })
        
        for v in pre_violations:
            result.add_error(v)
        
        if age is not None:
            if age < 6 or age > 100:
                result.add_error(ConstraintViolation(
                    constraint_type=ConstraintType.CHECK,
                    constraint_name="ck_student_age",
                    field_name="age",
                    value=age,
                    message=f"年龄 {age} 超出有效范围（6-100）",
                    severity="error",
                    suggestion="请输入6到100之间的年龄"
                ))
        
        if score is not None:
            if score < 0 or score > 100:
                result.add_error(ConstraintViolation(
                    constraint_type=ConstraintType.CHECK,
                    constraint_name="ck_student_score",
                    field_name="score",
                    value=score,
                    message=f"成绩 {score} 超出有效范围（0-100）",
                    severity="error",
                    suggestion="请输入0到100之间的成绩"
                ))
        
        if not result.is_valid:
            return result
        
        existing = self._db.query(
            "SELECT student_id, name FROM students WHERE student_id = ?",
            (student_id,)
        )
        
        if existing:
            result.add_error(ConstraintViolation(
                constraint_type=ConstraintType.UNIQUE,
                constraint_name="pk_students_student_id",
                field_name="student_id",
                value=student_id,
                message=f"学号 '{student_id}' 已存在",
                severity="error",
                suggestion=f"学号 {student_id} 已被学生 '{existing[0].get('name')}' 使用，请使用其他学号"
            ))
            return result
        
        existing_name = self._db.query(
            "SELECT student_id, name FROM students WHERE name = ?",
            (name,)
        )
        
        if existing_name:
            result.add_warning(f"姓名 '{name}' 已存在于学号 {existing_name[0]['student_id']}")
        
        before_count = self._db.get_table_count("students")
        
        self._db.begin_transaction()
        
        try:
            sql = """
                INSERT INTO students (student_id, name, age, score, created_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            """
            success, error_msg = self._db.execute(sql, (student_id, name, age, score))
            
            if not success:
                result.add_error(ConstraintViolation(
                    constraint_type=ConstraintType.CHECK,
                    constraint_name="insert_failed",
                    field_name="data",
                    value=f"{student_id}, {name}",
                    message=f"插入失败: {error_msg}",
                    severity="error"
                ))
                self._db.rollback()
                return result
            
            after_count = self._db.get_table_count("students")
            
            result.affected_records_preview = [{
                "student_id": student_id,
                "name": name,
                "age": age,
                "score": score,
                "operation": "INSERT"
            }]
            
            result.passed_constraints = [
                "主键唯一性检查通过",
                "数据类型验证通过",
                "范围约束验证通过"
            ]
            
            result.execution_plan.append(f"验证通过: 插入后记录数将从 {before_count} 增加到 {after_count}")
            result.execution_plan.append("事务将回滚，真实数据不受影响")
            
            self._db.rollback()
            
            after_rollback_count = self._db.get_table_count("students")
            if after_rollback_count == before_count:
                result.passed_constraints.append("事务回滚验证通过（数据未被持久化）")
            else:
                result.add_warning("事务回滚可能存在问题")
            
            return result
            
        except Exception as e:
            self._db.rollback()
            result.add_error(ConstraintViolation(
                constraint_type=ConstraintType.CHECK,
                constraint_name="unexpected_error",
                field_name="system",
                value=None,
                message=f"执行预演时发生错误: {str(e)}",
                severity="error"
            ))
            return result
    
    def dry_run_update_student(self,
                                student_id: str,
                                updates: Dict[str, Any]) -> IntegrityCheckResult:
        """
        预演更新学生操作
        """
        result = IntegrityCheckResult(
            plan_id=f"DRY-{uuid.uuid4().hex[:8].upper()}",
            is_valid=True
        )
        
        if self._db is None:
            self.initialize()
        
        result.execution_plan.append(f"准备执行: UPDATE students SET {', '.join([f'{k}=?' for k in updates.keys()])} WHERE student_id = '{student_id}'")
        
        existing = self._db.query(
            "SELECT * FROM students WHERE student_id = ?",
            (student_id,)
        )
        
        if not existing:
            result.add_error(ConstraintViolation(
                constraint_type=ConstraintType.FOREIGN_KEY,
                constraint_name="student_not_found",
                field_name="student_id",
                value=student_id,
                message=f"学生 '{student_id}' 不存在",
                severity="error"
            ))
            return result
        
        original_data = existing[0]
        result.affected_records_preview = [{
            "student_id": student_id,
            "operation": "UPDATE",
            "original": original_data,
            "updates": updates
        }]
        
        if "score" in updates:
            score = updates["score"]
            if score is not None and (score < 0 or score > 100):
                result.add_error(ConstraintViolation(
                    constraint_type=ConstraintType.CHECK,
                    constraint_name="ck_student_score",
                    field_name="score",
                    value=score,
                    message=f"成绩 {score} 超出有效范围（0-100）",
                    severity="error"
                ))
                return result
        
        if "age" in updates:
            age = updates["age"]
            if age is not None and (age < 6 or age > 100):
                result.add_error(ConstraintViolation(
                    constraint_type=ConstraintType.CHECK,
                    constraint_name="ck_student_age",
                    field_name="age",
                    value=age,
                    message=f"年龄 {age} 超出有效范围（6-100）",
                    severity="error"
                ))
                return result
        
        if "name" in updates:
            name = updates["name"]
            existing_name = self._db.query(
                "SELECT student_id FROM students WHERE name = ? AND student_id != ?",
                (name, student_id)
            )
            if existing_name:
                result.add_error(ConstraintViolation(
                    constraint_type=ConstraintType.UNIQUE,
                    constraint_name="uq_student_name",
                    field_name="name",
                    value=name,
                    message=f"姓名 '{name}' 已被学号 {existing_name[0]['student_id']} 使用",
                    severity="error"
                ))
                return result
        
        self._db.begin_transaction()
        
        try:
            set_clause = ", ".join([f"{k} = ?" for k in updates.keys()])
            values = list(updates.values()) + [student_id]
            
            sql = f"UPDATE students SET {set_clause} WHERE student_id = ?"
            success, error_msg = self._db.execute(sql, tuple(values))
            
            if not success:
                result.add_error(ConstraintViolation(
                    constraint_type=ConstraintType.CHECK,
                    constraint_name="update_failed",
                    field_name="data",
                    value=str(updates),
                    message=f"更新失败: {error_msg}",
                    severity="error"
                ))
                self._db.rollback()
                return result
            
            result.passed_constraints = [
                "学生存在性检查通过",
                "数据类型验证通过",
                "范围约束验证通过",
                "唯一性约束验证通过"
            ]
            
            result.execution_plan.append("验证通过: 更新操作将成功执行")
            result.execution_plan.append("事务将回滚，真实数据不受影响")
            
            self._db.rollback()
            
            return result
            
        except Exception as e:
            self._db.rollback()
            result.add_error(ConstraintViolation(
                constraint_type=ConstraintType.CHECK,
                constraint_name="unexpected_error",
                field_name="system",
                value=None,
                message=f"执行预演时发生错误: {str(e)}",
                severity="error"
            ))
            return result
    
    def dry_run_delete_student(self, student_id: str) -> IntegrityCheckResult:
        """
        预演删除学生操作
        """
        result = IntegrityCheckResult(
            plan_id=f"DRY-{uuid.uuid4().hex[:8].upper()}",
            is_valid=True
        )
        
        if self._db is None:
            self.initialize()
        
        result.execution_plan.append(f"准备执行: DELETE FROM students WHERE student_id = '{student_id}'")
        
        existing = self._db.query(
            "SELECT * FROM students WHERE student_id = ?",
            (student_id,)
        )
        
        if not existing:
            result.add_error(ConstraintViolation(
                constraint_type=ConstraintType.FOREIGN_KEY,
                constraint_name="student_not_found",
                field_name="student_id",
                value=student_id,
                message=f"学生 '{student_id}' 不存在",
                severity="error"
            ))
            return result
        
        student_data = existing[0]
        result.affected_records_preview = [{
            "student_id": student_id,
            "name": student_data.get("name"),
            "operation": "DELETE",
            "original": student_data
        }]
        
        self._db.begin_transaction()
        
        try:
            sql = "DELETE FROM students WHERE student_id = ?"
            success, error_msg = self._db.execute(sql, (student_id,))
            
            if not success:
                result.add_error(ConstraintViolation(
                    constraint_type=ConstraintType.CHECK,
                    constraint_name="delete_failed",
                    field_name="student_id",
                    value=student_id,
                    message=f"删除失败: {error_msg}",
                    severity="error"
                ))
                self._db.rollback()
                return result
            
            result.passed_constraints = [
                "学生存在性检查通过",
                "删除操作验证通过"
            ]
            
            result.execution_plan.append(f"验证通过: 学生 {student_id} ({student_data.get('name')}) 将被删除")
            result.execution_plan.append("事务将回滚，真实数据不受影响")
            
            result.add_warning(f"删除操作不可撤销，请确认是否要删除学生 {student_data.get('name')}")
            
            self._db.rollback()
            
            return result
            
        except Exception as e:
            self._db.rollback()
            result.add_error(ConstraintViolation(
                constraint_type=ConstraintType.CHECK,
                constraint_name="unexpected_error",
                field_name="system",
                value=None,
                message=f"执行预演时发生错误: {str(e)}",
                severity="error"
            ))
            return result
    
    def close(self) -> None:
        """关闭资源"""
        if self._db:
            self._db.close()
