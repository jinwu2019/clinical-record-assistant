"""
结构化中间层 API 测试。
"""
from core.order_processor import OrderProcessor
from core.lab_analyzer import LabAnalyzer
from core.models import StructuredOrder, StructuredLabItem, LabSnapshot


# ─────────────────────────────────────────
# StructuredOrder
# ─────────────────────────────────────────

def test_parse_orders_structured_basic():
    p = OrderProcessor()
    text = "阿司匹林肠溶片 100mg qd po；呋塞米片 20mg bid po；"
    orders = p.parse_orders_structured(text)
    assert len(orders) >= 2
    drugs = [o.drug for o in orders]
    assert any("阿司匹林" in d for d in drugs)
    assert any("呋塞米" in d for d in drugs)

    for o in orders:
        assert isinstance(o, StructuredOrder)
        assert o.raw  # 原始行必须保留


def test_parse_orders_structured_empty():
    p = OrderProcessor()
    assert p.parse_orders_structured("") == []


def test_structured_order_normalized_key_identity():
    a = StructuredOrder(drug="阿司匹林", dose="100mg", freq="qd", route="po")
    b = StructuredOrder(drug="阿司匹林", dose=" 100mg", freq="QD", route="PO")
    assert a.normalized_key() == b.normalized_key()


def test_structured_order_roundtrip():
    o = StructuredOrder(
        drug="阿司匹林", dose="100mg", freq="qd", route="po",
        clinical_use="抗血小板聚集", raw="阿司匹林 100mg qd po",
    )
    restored = StructuredOrder.from_dict(o.to_dict())
    assert restored == o


# ─────────────────────────────────────────
# LabSnapshot
# ─────────────────────────────────────────

def test_parse_lab_structured_contains_abnormal():
    a = LabAnalyzer()
    snap = a.parse_lab_structured(
        "肌酐 452 μmol/L,钾 6.1 mmol/L,血红蛋白 135 g/L"
    )
    assert isinstance(snap, LabSnapshot)
    assert not snap.is_empty()

    # 肌酐和钾应被识别且状态异常
    names = list(snap.items.keys())
    assert "肌酐" in names
    assert "钾" in names

    crea = snap.items["肌酐"]
    assert crea.value == 452
    assert crea.status in ("high", "critical")

    k = snap.items["钾"]
    # 6.1 高于 5.5（high）但低于 crit_high 6.5，实际状态为 high
    assert k.status in ("high", "critical")


def test_parse_lab_structured_keeps_normal():
    """解析应保留正常指标，以便 diff 识别'由异常转正常'。"""
    a = LabAnalyzer()
    snap = a.parse_lab_structured("肌酐 80 μmol/L,钾 4.2 mmol/L")
    assert "肌酐" in snap.items
    assert snap.items["肌酐"].status == "normal"


def test_parse_lab_structured_empty():
    a = LabAnalyzer()
    snap = a.parse_lab_structured("")
    assert snap.is_empty()


def test_lab_snapshot_roundtrip():
    a = LabAnalyzer()
    snap = a.parse_lab_structured("肌酐 452 μmol/L,钾 6.1 mmol/L")
    restored = LabSnapshot.from_dict(snap.to_dict())
    assert restored.items.keys() == snap.items.keys()
    for k in snap.items:
        assert restored.items[k].value == snap.items[k].value
        assert restored.items[k].status == snap.items[k].status


def test_abnormal_items_helper():
    a = LabAnalyzer()
    snap = a.parse_lab_structured(
        "肌酐 452 μmol/L,钾 4.2 mmol/L"
    )
    ab = snap.abnormal_items()
    names = [it.canonical_name for it in ab]
    assert "肌酐" in names
    assert "钾" not in names
