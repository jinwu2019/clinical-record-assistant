"""
住院会话相关的数据模型。
──────────────────────
一次"住院会话"对应一位患者的单次住院期间，内部按天组织 DailySnapshot。

保持 Python 3.8 兼容。
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Dict, List, Optional

from core.models import LabSnapshot, StructuredOrder


@dataclass
class AdmissionSession:
    """一次住院会话（≈ 一位患者的一次住院期间）。

    字段保持扁平 + 以 str 为主，便于 SQLite 列存与未来加密。
    """
    id: Optional[int] = None
    patient_name: str = ""
    gender: str = ""
    age: str = ""
    medical_record_no: str = ""   # 住院号 / 病案号
    admission_date: str = ""      # YYYY-MM-DD
    discharge_date: str = ""      # 留空表示在院
    chief_complaint: str = ""
    present_illness: str = ""
    past_history: str = ""
    diagnoses: List[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""

    def display_title(self) -> str:
        bits = [self.patient_name or "未命名", self.medical_record_no, self.admission_date]
        return " | ".join(b for b in bits if b)

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class DailySnapshot:
    """某一天的医嘱 + 检验快照。"""
    session_id: int
    date: str                       # YYYY-MM-DD
    orders: List[StructuredOrder] = field(default_factory=list)
    labs: Optional[LabSnapshot] = None
    events: str = ""                # 当日其它事件（手术、操作等）备注
    updated_at: str = ""

    def orders_as_dicts(self) -> List[Dict]:
        return [o.to_dict() for o in self.orders]

    def labs_as_dict(self) -> Optional[Dict]:
        return self.labs.to_dict() if self.labs is not None else None


def now_iso() -> str:
    """统一时间戳格式：本地 ISO-8601，秒精度。"""
    return datetime.now().replace(microsecond=0).isoformat()


def today_iso() -> str:
    """统一日期格式：YYYY-MM-DD。"""
    return datetime.now().strftime("%Y-%m-%d")
