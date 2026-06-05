"""
SessionStore 的测试：使用 tmp_path 做隔离，不碰真实 %APPDATA%。
"""
import os
import pytest

from core.lab_analyzer import LabAnalyzer
from core.order_processor import OrderProcessor
from core.session_models import AdmissionSession
from core.session_store import SessionStore


@pytest.fixture
def store(tmp_path):
    db_path = tmp_path / "test_sessions.db"
    s = SessionStore(db_path=str(db_path))
    yield s
    s.close()


def _sample_session() -> AdmissionSession:
    return AdmissionSession(
        patient_name="张三",
        gender="男",
        age="65",
        medical_record_no="H000001",
        admission_date="2026-04-21",
        chief_complaint="胸痛 2 小时",
        present_illness="患者 2 小时前无明显诱因出现胸痛…",
        past_history="高血压 10 年",
        diagnoses=["急性非 ST 段抬高型心肌梗死", "高血压 3 级"],
    )


def test_create_and_get_session(store):
    s = _sample_session()
    sid = store.create_session(s)
    assert sid > 0
    assert s.id == sid

    restored = store.get_session(sid)
    assert restored is not None
    assert restored.patient_name == "张三"
    assert restored.diagnoses == ["急性非 ST 段抬高型心肌梗死", "高血压 3 级"]
    assert restored.created_at and restored.updated_at


def test_list_sessions_order_by_admission_date(store):
    s1 = AdmissionSession(patient_name="A", admission_date="2026-04-10")
    s2 = AdmissionSession(patient_name="B", admission_date="2026-04-20")
    s3 = AdmissionSession(patient_name="C", admission_date="")  # 无入院日期

    store.create_session(s1)
    store.create_session(s2)
    store.create_session(s3)

    names = [s.patient_name for s in store.list_sessions()]
    # 最近入院优先
    assert names[0] == "B"
    assert names[1] == "A"


def test_update_session(store):
    sid = store.create_session(_sample_session())
    s = store.get_session(sid)
    s.discharge_date = "2026-04-28"
    s.diagnoses.append("陈旧性脑梗死")
    store.update_session(s)

    restored = store.get_session(sid)
    assert restored.discharge_date == "2026-04-28"
    assert "陈旧性脑梗死" in restored.diagnoses


def test_upsert_daily_snapshot_orders_and_labs(store):
    sid = store.create_session(_sample_session())
    op = OrderProcessor()
    la = LabAnalyzer()

    orders_d1 = op.parse_orders_structured(
        "阿司匹林 100mg qd po；美托洛尔 47.5mg qd po；"
    )
    labs_d1 = la.parse_lab_structured("肌酐 452 μmol/L,钾 6.1 mmol/L")
    store.upsert_daily_snapshot(sid, "2026-04-21", orders_d1, labs_d1)

    d1 = store.get_daily_snapshot(sid, "2026-04-21")
    assert d1 is not None
    assert len(d1.orders) >= 2
    assert d1.labs is not None
    assert "肌酐" in d1.labs.items
    assert d1.labs.items["肌酐"].value == 452


def test_upsert_daily_snapshot_overwrite(store):
    sid = store.create_session(_sample_session())
    op = OrderProcessor()

    # Day1 初次写
    o1 = op.parse_orders_structured("阿司匹林 100mg qd po；")
    store.upsert_daily_snapshot(sid, "2026-04-21", o1, None)

    # Day1 覆盖
    o2 = op.parse_orders_structured(
        "阿司匹林 100mg qd po；美托洛尔 47.5mg qd po；"
    )
    store.upsert_daily_snapshot(sid, "2026-04-21", o2, None)

    d = store.get_daily_snapshot(sid, "2026-04-21")
    drugs = [o.drug for o in d.orders]
    assert any("美托洛尔" in x for x in drugs)


def test_upsert_daily_partial_keeps_existing(store):
    """传 None 表示不修改，已有字段应保留。"""
    sid = store.create_session(_sample_session())
    op = OrderProcessor()
    la = LabAnalyzer()

    orders = op.parse_orders_structured("阿司匹林 100mg qd po；")
    labs = la.parse_lab_structured("肌酐 452 μmol/L")
    store.upsert_daily_snapshot(sid, "2026-04-21", orders, labs)

    # 只更新 events，保留 orders/labs
    store.upsert_daily_snapshot(sid, "2026-04-21", None, None, events="今日行 CTA")
    d = store.get_daily_snapshot(sid, "2026-04-21")
    assert d.events == "今日行 CTA"
    assert len(d.orders) >= 1
    assert d.labs is not None and "肌酐" in d.labs.items


def test_list_daily_snapshots_order(store):
    sid = store.create_session(_sample_session())
    store.upsert_daily_snapshot(sid, "2026-04-22", [], None)
    store.upsert_daily_snapshot(sid, "2026-04-21", [], None)
    dates = [d.date for d in store.list_daily_snapshots(sid)]
    assert dates == ["2026-04-21", "2026-04-22"]


def test_save_and_list_notes(store):
    sid = store.create_session(_sample_session())
    nid = store.save_note(sid, "入院记录", "这是入院记录正文。")
    assert nid > 0
    notes = store.list_notes(sid)
    assert len(notes) == 1
    assert notes[0]["kind"] == "入院记录"

    store.save_note(sid, "病程", "病程记录 D1。")
    assert len(store.list_notes(sid)) == 2
    assert len(store.list_notes(sid, kind="病程")) == 1


def test_delete_session_cascades(store):
    sid = store.create_session(_sample_session())
    store.upsert_daily_snapshot(sid, "2026-04-21", [], None)
    store.save_note(sid, "入院记录", "xxx")

    store.delete_session(sid)
    assert store.get_session(sid) is None
    assert store.list_daily_snapshots(sid) == []
    assert store.list_notes(sid) == []


def test_reopen_db_persists_data(tmp_path):
    db = str(tmp_path / "persist.db")
    s1 = SessionStore(db_path=db)
    sid = s1.create_session(AdmissionSession(patient_name="李四"))
    s1.close()

    s2 = SessionStore(db_path=db)
    assert s2.get_session(sid) is not None
    assert s2.get_session(sid).patient_name == "李四"
    s2.close()
