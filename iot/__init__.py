from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Callable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, date
import json
import threading
import time


class DeviceType(Enum):
    """设备类型"""
    RFID_READER = "rfid_reader"
    ACCESS_CONTROL = "access_control"
    CAMERA = "camera"
    SENSOR = "sensor"
    BEACON = "beacon"
    SMART_CARD = "smart_card"
    TERMINAL = "terminal"


class LocationType(Enum):
    """位置类型"""
    CLASSROOM = "classroom"
    DORMITORY = "dormitory"
    LIBRARY = "library"
    CANTEEN = "canteen"
    GATE = "gate"
    LABORATORY = "laboratory"
    PLAYGROUND = "playground"
    OFFICE = "office"
    OTHER = "other"


class EventType(Enum):
    """事件类型"""
    CHECK_IN = "check_in"
    CHECK_OUT = "check_out"
    ACCESS_GRANTED = "access_granted"
    ACCESS_DENIED = "access_denied"
    MOVEMENT = "movement"
    PRESENCE_DETECTED = "presence_detected"
    ALERT = "alert"


@dataclass
class DeviceInfo:
    """设备信息"""
    device_id: str
    device_type: DeviceType
    name: str
    location: str
    location_type: LocationType
    is_online: bool = True
    last_seen: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AttendanceRecord:
    """考勤记录"""
    record_id: str
    student_id: str
    device_id: str
    location: str
    location_type: LocationType
    event_type: EventType
    timestamp: datetime = field(default_factory=datetime.now)
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SpaceLocation:
    """空间位置"""
    location_id: str
    name: str
    location_type: LocationType
    floor: Optional[int] = None
    building: str = ""
    capacity: Optional[int] = None
    coordinates: Optional[Dict[str, float]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class StudentLocation:
    """学生位置追踪"""
    student_id: str
    location_id: str
    location_name: str
    location_type: LocationType
    first_seen: datetime
    last_seen: datetime
    duration_seconds: int = 0
    is_current: bool = False


class IoTDevice(ABC):
    """
    IoT 设备抽象基类
    """
    
    def __init__(self, device_info: DeviceInfo):
        self._info = device_info
        self._is_running = False
        self._callbacks: List[Callable] = []
        self._last_event: Optional[AttendanceRecord] = None
    
    @property
    def device_id(self) -> str:
        return self._info.device_id
    
    @property
    def info(self) -> DeviceInfo:
        return self._info
    
    @property
    def is_online(self) -> bool:
        return self._info.is_online
    
    @property
    def last_event(self) -> Optional[AttendanceRecord]:
        return self._last_event
    
    def add_callback(self, callback: Callable[[AttendanceRecord], None]):
        """添加事件回调"""
        self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable[[AttendanceRecord], None]):
        """移除事件回调"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    def _notify_callbacks(self, record: AttendanceRecord):
        """通知所有回调"""
        self._last_event = record
        for callback in self._callbacks:
            try:
                callback(record)
            except Exception:
                pass
    
    @abstractmethod
    def connect(self) -> bool:
        """连接设备"""
        pass
    
    @abstractmethod
    def disconnect(self) -> bool:
        """断开设备"""
        pass
    
    @abstractmethod
    def read_data(self) -> Dict[str, Any]:
        """读取设备数据"""
        pass
    
    @abstractmethod
    def start_monitoring(self):
        """开始监控"""
        pass
    
    @abstractmethod
    def stop_monitoring(self):
        """停止监控"""
        pass


class MockRFIDReader(IoTDevice):
    """
    Mock RFID 读卡器
    
    用于演示和测试
    """
    
    def __init__(self, device_info: DeviceInfo):
        super().__init__(device_info)
        self._mock_students: List[str] = []
        self._monitor_thread: Optional[threading.Thread] = None
        self._interval: float = 2.0
    
    def set_mock_students(self, student_ids: List[str]):
        """设置模拟学生ID"""
        self._mock_students = student_ids
    
    def connect(self) -> bool:
        self._info.is_online = True
        self._info.last_seen = datetime.now()
        return True
    
    def disconnect(self) -> bool:
        self._info.is_online = False
        self._is_running = False
        return True
    
    def read_data(self) -> Dict[str, Any]:
        if not self._mock_students:
            return {"status": "no_data"}
        
        import random
        student_id = random.choice(self._mock_students)
        event_type = random.choice([EventType.CHECK_IN, EventType.CHECK_OUT])
        
        return {
            "student_id": student_id,
            "event_type": event_type.value,
            "timestamp": datetime.now().isoformat(),
            "confidence": random.uniform(0.8, 1.0)
        }
    
    def _monitor_loop(self):
        """监控循环"""
        while self._is_running:
            try:
                data = self.read_data()
                if "student_id" in data:
                    record = AttendanceRecord(
                        record_id=f"REC-{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
                        student_id=data["student_id"],
                        device_id=self._info.device_id,
                        location=self._info.location,
                        location_type=self._info.location_type,
                        event_type=EventType(data.get("event_type", "check_in")),
                        timestamp=datetime.now(),
                        confidence=data.get("confidence", 1.0)
                    )
                    self._notify_callbacks(record)
            except Exception:
                pass
            
            time.sleep(self._interval)
    
    def start_monitoring(self):
        if self._is_running:
            return
        
        self._is_running = True
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()
    
    def stop_monitoring(self):
        self._is_running = False
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5.0)


class SmartCardSystem:
    """
    校园一卡通系统接口
    """
    
    def __init__(self):
        self._card_bindings: Dict[str, str] = {}
        self._devices: Dict[str, IoTDevice] = {}
        self._attendance_records: List[AttendanceRecord] = []
        self._student_locations: Dict[str, StudentLocation] = {}
        self._spaces: Dict[str, SpaceLocation] = {}
        self._setup_default_spaces()
    
    def _setup_default_spaces(self):
        """设置默认空间"""
        default_spaces = [
            SpaceLocation(
                location_id="LOC-CLASS-001",
                name="高一(1)班教室",
                location_type=LocationType.CLASSROOM,
                floor=3,
                building="教学楼A",
                capacity=50
            ),
            SpaceLocation(
                location_id="LOC-CLASS-002",
                name="高一(2)班教室",
                location_type=LocationType.CLASSROOM,
                floor=3,
                building="教学楼A",
                capacity=48
            ),
            SpaceLocation(
                location_id="LOC-LIB-001",
                name="图书馆",
                location_type=LocationType.LIBRARY,
                floor=1,
                building="图书馆",
                capacity=200
            ),
            SpaceLocation(
                location_id="LOC-GATE-001",
                name="校门",
                location_type=LocationType.GATE,
                building="校门"
            ),
            SpaceLocation(
                location_id="LOC-DORM-001",
                name="学生宿舍1号楼",
                location_type=LocationType.DORMITORY,
                floor=1,
                building="宿舍区",
                capacity=100
            ),
        ]
        
        for space in default_spaces:
            self._spaces[space.location_id] = space
    
    def bind_card(self, student_id: str, card_id: str):
        """绑定学生与一卡通"""
        self._card_bindings[card_id] = student_id
    
    def unbind_card(self, card_id: str):
        """解绑一卡通"""
        if card_id in self._card_bindings:
            del self._card_bindings[card_id]
    
    def get_student_by_card(self, card_id: str) -> Optional[str]:
        """根据卡号获取学生ID"""
        return self._card_bindings.get(card_id)
    
    def add_device(self, device: IoTDevice):
        """添加设备"""
        self._devices[device.device_id] = device
        device.add_callback(self._on_device_event)
    
    def remove_device(self, device_id: str):
        """移除设备"""
        if device_id in self._devices:
            del self._devices[device_id]
    
    def get_device(self, device_id: str) -> Optional[IoTDevice]:
        """获取设备"""
        return self._devices.get(device_id)
    
    def list_devices(self) -> List[DeviceInfo]:
        """列出所有设备信息"""
        return [d.info for d in self._devices.values()]
    
    def _on_device_event(self, record: AttendanceRecord):
        """设备事件回调"""
        self._attendance_records.append(record)
        self._update_student_location(record)
    
    def _update_student_location(self, record: AttendanceRecord):
        """更新学生位置"""
        student_id = record.student_id
        
        if student_id in self._student_locations:
            current = self._student_locations[student_id]
            if current.is_current:
                current.is_current = False
                current.duration_seconds += int((record.timestamp - current.last_seen).total_seconds())
        
        for space_id, space in self._spaces.items():
            if record.location == space.name or record.location_type == space.location_type:
                location = StudentLocation(
                    student_id=student_id,
                    location_id=space_id,
                    location_name=space.name,
                    location_type=space.location_type,
                    first_seen=record.timestamp,
                    last_seen=record.timestamp,
                    is_current=True
                )
                self._student_locations[student_id] = location
                break
    
    def get_attendance_records(self,
                                 student_id: Optional[str] = None,
                                 start_date: Optional[date] = None,
                                 end_date: Optional[date] = None,
                                 event_type: Optional[EventType] = None) -> List[AttendanceRecord]:
        """
        查询考勤记录
        
        Args:
            student_id: 学生ID（可选）
            start_date: 开始日期
            end_date: 结束日期
            event_type: 事件类型
            
        Returns:
            List[AttendanceRecord]: 考勤记录列表
        """
        records = self._attendance_records
        
        if student_id:
            records = [r for r in records if r.student_id == student_id]
        
        if start_date:
            records = [r for r in records if r.timestamp.date() >= start_date]
        
        if end_date:
            records = [r for r in records if r.timestamp.date() <= end_date]
        
        if event_type:
            records = [r for r in records if r.event_type == event_type]
        
        return records
    
    def get_current_location(self, student_id: str) -> Optional[StudentLocation]:
        """获取学生当前位置"""
        location = self._student_locations.get(student_id)
        if location and location.is_current:
            return location
        return None
    
    def get_all_current_locations(self) -> List[StudentLocation]:
        """获取所有学生当前位置"""
        return [loc for loc in self._student_locations.values() if loc.is_current]
    
    def get_attendance_summary(self,
                                student_id: Optional[str] = None,
                                start_date: Optional[date] = None,
                                end_date: Optional[date] = None) -> Dict[str, Any]:
        """
        获取考勤统计摘要
        
        Returns:
            Dict[str, Any]: 统计摘要
        """
        records = self.get_attendance_records(
            student_id=student_id,
            start_date=start_date,
            end_date=end_date
        )
        
        check_ins = [r for r in records if r.event_type == EventType.CHECK_IN]
        check_outs = [r for r in records if r.event_type == EventType.CHECK_OUT]
        access_denied = [r for r in records if r.event_type == EventType.ACCESS_DENIED]
        
        return {
            "total_records": len(records),
            "check_in_count": len(check_ins),
            "check_out_count": len(check_outs),
            "access_denied_count": len(access_denied),
            "first_record": records[0].timestamp.isoformat() if records else None,
            "last_record": records[-1].timestamp.isoformat() if records else None,
        }
    
    def generate_attendance_report(self,
                                    student_id: str,
                                    start_date: Optional[date] = None,
                                    end_date: Optional[date] = None) -> str:
        """
        生成考勤报告
        
        Args:
            student_id: 学生ID
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            str: 考勤报告文本
        """
        records = self.get_attendance_records(
            student_id=student_id,
            start_date=start_date,
            end_date=end_date
        )
        
        summary = self.get_attendance_summary(
            student_id=student_id,
            start_date=start_date,
            end_date=end_date
        )
        
        current_location = self.get_current_location(student_id)
        
        lines = [
            f"# 📋 考勤报告",
            f"",
            f"## 基本信息",
            f"- **学号：** {student_id}",
            f"- **报告周期：** {start_date or '全部'} 至 {end_date or '至今'}",
            f"",
            f"## 统计摘要",
            f"- **总记录数：** {summary['total_records']}",
            f"- **打卡次数：** {summary['check_in_count']}",
            f"- **签退次数：** {summary['check_out_count']}",
            f"- **被拒绝访问：** {summary['access_denied_count']}",
            f"",
        ]
        
        if current_location:
            lines.append("## 当前位置")
            lines.append(f"- **位置：** {current_location.location_name}")
            lines.append(f"- **类型：** {current_location.location_type.value}")
            lines.append(f"- **首次出现：** {current_location.first_seen.strftime('%Y-%m-%d %H:%M:%S')}")
            lines.append(f"- **最近更新：** {current_location.last_seen.strftime('%Y-%m-%d %H:%M:%S')}")
            if current_location.duration_seconds > 60:
                minutes = current_location.duration_seconds // 60
                lines.append(f"- **停留时间：** {minutes} 分钟")
            lines.append("")
        
        if records:
            lines.append("## 最近记录")
            lines.append("")
            lines.append("| 时间 | 位置 | 事件类型 |")
            lines.append("|------|------|----------|")
            
            recent_records = records[-10:] if len(records) > 10 else records
            for record in reversed(recent_records):
                event_names = {
                    EventType.CHECK_IN: "签到",
                    EventType.CHECK_OUT: "签退",
                    EventType.ACCESS_GRANTED: "授权通行",
                    EventType.ACCESS_DENIED: "拒绝访问",
                }
                lines.append(
                    f"| {record.timestamp.strftime('%Y-%m-%d %H:%M')} | "
                    f"{record.location} | "
                    f"{event_names.get(record.event_type, record.event_type.value)} |"
                )
        
        return "\n".join(lines)
    
    def start_all_monitoring(self):
        """启动所有设备监控"""
        for device in self._devices.values():
            device.connect()
            device.start_monitoring()
    
    def stop_all_monitoring(self):
        """停止所有设备监控"""
        for device in self._devices.values():
            device.stop_monitoring()
            device.disconnect()


def create_mock_iot_system(student_ids: Optional[List[str]] = None) -> SmartCardSystem:
    """
    创建 Mock IoT 系统（用于演示）
    
    Args:
        student_ids: 模拟学生ID列表
        
    Returns:
        SmartCardSystem: 一卡通系统实例
    """
    system = SmartCardSystem()
    
    mock_students = student_ids or ["S001", "S002", "S003", "S004", "S005"]
    
    devices_info = [
        DeviceInfo(
            device_id="RFID-GATE-001",
            device_type=DeviceType.RFID_READER,
            name="校门读卡器",
            location="校门",
            location_type=LocationType.GATE
        ),
        DeviceInfo(
            device_id="RFID-CLASS-001",
            device_type=DeviceType.RFID_READER,
            name="高一(1)班教室读卡器",
            location="高一(1)班教室",
            location_type=LocationType.CLASSROOM
        ),
        DeviceInfo(
            device_id="RFID-LIB-001",
            device_type=DeviceType.RFID_READER,
            name="图书馆入口读卡器",
            location="图书馆",
            location_type=LocationType.LIBRARY
        ),
    ]
    
    for info in devices_info:
        reader = MockRFIDReader(info)
        reader.set_mock_students(mock_students)
        system.add_device(reader)
    
    for i, sid in enumerate(mock_students, 1):
        system.bind_card(sid, f"CARD-{i:06d}")
    
    return system
