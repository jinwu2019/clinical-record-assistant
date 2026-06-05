"""
结构化中间数据模型
──────────────────
把医嘱、检验等原始文本解析的结果封装成可跨模块流转的 dataclass，
供 session_store、病程 diff、入院/首程/查房生成器复用。

保持对 Python 3.8 的兼容：只用 typing.List/Dict/Optional，不用 3.9+ 语法。
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional


# ─────────────────────────────────────────
# 医嘱
# ─────────────────────────────────────────

@dataclass
class StructuredOrder:
    """结构化医嘱条目。

    drug/dose/freq/route/clinical_use 与 ParsedOrder 同义，
    额外记录原始行 raw 便于审计与 diff 追溯。
    """
    drug: str = ""
    dose: str = ""
    freq: str = ""
    route: str = ""
    clinical_use: str = ""
    raw: str = ""

    def normalized_key(self) -> str:
        """同药同剂型去重用的键：药名+剂量+频次+途径（小写、去空白）。

        drug_key 不做强归一化（让 core/order_processor 的 _normalize_drug_key
        在需要时承担更复杂的工作），这里只做轻量清理，保证 diff 能命中。
        """
        def _c(s: str) -> str:
            return (s or "").replace(" ", "").lower()
        return "{0}|{1}|{2}|{3}".format(
            _c(self.drug), _c(self.dose), _c(self.freq), _c(self.route)
        )

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict) -> "StructuredOrder":
        return cls(
            drug=d.get("drug", ""),
            dose=d.get("dose", ""),
            freq=d.get("freq", ""),
            route=d.get("route", ""),
            clinical_use=d.get("clinical_use", ""),
            raw=d.get("raw", ""),
        )


# ─────────────────────────────────────────
# 检验
# ─────────────────────────────────────────

@dataclass
class StructuredLabItem:
    """单项检验指标。

    canonical_name: 规范名（对应 CANON_REF key）
    raw_name:       原始输入名
    status:         normal / low / high / critical
    deviation:      偏离比例（_deviation_ratio 的返回）
    group:          所属系统分组（肾功能、电解质、…）
    """
    canonical_name: str = ""
    raw_name: str = ""
    value: float = 0.0
    unit: str = ""
    status: str = "normal"
    deviation: float = 1.0
    group: str = ""

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict) -> "StructuredLabItem":
        return cls(
            canonical_name=d.get("canonical_name", ""),
            raw_name=d.get("raw_name", ""),
            value=float(d.get("value", 0.0)),
            unit=d.get("unit", ""),
            status=d.get("status", "normal"),
            deviation=float(d.get("deviation", 1.0)),
            group=d.get("group", ""),
        )


@dataclass
class LabSnapshot:
    """一次检验快照：一批指标的集合。

    items: 以 canonical_name 为键，包含所有被识别的指标（含正常项）。
           病程 diff 依赖正常项也留存，以便识别"由异常转正常"。
    raw_text: 输入原文，调试/审计留档。
    """
    items: Dict[str, StructuredLabItem] = field(default_factory=dict)
    raw_text: str = ""

    def is_empty(self) -> bool:
        return not self.items

    def abnormal_items(self) -> List[StructuredLabItem]:
        return [it for it in self.items.values() if it.status != "normal"]

    def to_dict(self) -> Dict:
        return {
            "items": {k: v.to_dict() for k, v in self.items.items()},
            "raw_text": self.raw_text,
        }

    @classmethod
    def from_dict(cls, d: Dict) -> "LabSnapshot":
        items_raw = d.get("items", {}) or {}
        items = {
            k: StructuredLabItem.from_dict(v) for k, v in items_raw.items()
        }
        return cls(items=items, raw_text=d.get("raw_text", ""))
