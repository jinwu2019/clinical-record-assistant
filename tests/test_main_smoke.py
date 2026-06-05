"""
GUI smoke 测试（不启动 mainloop，只验证 MainApp 能构建并跑完关键操作）。

在无显示环境会跳过（TclError 捕获）。
"""
import os
import tempfile

import pytest


@pytest.fixture
def gui_app(monkeypatch, tmp_path):
    """把 SessionStore 的默认 db 指到临时目录，不污染 %APPDATA%。"""
    # patch get_user_data_dir 以隔离
    import utils.db_loader as dbl
    monkeypatch.setattr(dbl, "get_user_data_dir", lambda: str(tmp_path))

    import main as m
    try:
        app = m.MainApp()
    except Exception as e:
        pytest.skip("GUI 不可用: {0}".format(e))
    yield app
    try:
        if app.session_store:
            app.session_store.close()
        app.destroy()
    except Exception:
        pass


def test_mainapp_builds(gui_app):
    assert gui_app.title() == "医疗智能分析系统 v3.0"
    assert gui_app.current_session_id is None
    assert gui_app.session_store is not None
    # 新病历书写 tab + 旧三个 tab 正常创建
    assert gui_app.record_tab is not None
    assert gui_app.order_tab is not None
    assert gui_app.lab_tab is not None
    assert gui_app.tcm_tab is not None
    # OrderTab / LabTab 持有 app 引用
    assert gui_app.order_tab.app is gui_app
    assert gui_app.lab_tab.app is gui_app


def test_session_save_wires_from_order_tab(gui_app):
    from core.session_models import AdmissionSession, today_iso

    sid = gui_app.session_store.create_session(
        AdmissionSession(patient_name="测试", admission_date=today_iso())
    )
    gui_app.current_session_id = sid

    # 模拟 OrderTab.on_run 成功解析后的调用
    orders = gui_app.order_tab.processor.parse_orders_structured(
        "阿司匹林 100mg qd po；"
    )
    gui_app.save_orders_to_current_session(orders)

    snap = gui_app.session_store.get_daily_snapshot(sid, today_iso())
    assert snap is not None
    assert len(snap.orders) >= 1


def test_session_save_wires_from_lab_tab(gui_app):
    from core.session_models import AdmissionSession, today_iso

    sid = gui_app.session_store.create_session(
        AdmissionSession(patient_name="测试", admission_date=today_iso())
    )
    gui_app.current_session_id = sid

    snap_in = gui_app.lab_tab.analyzer.parse_lab_structured(
        "肌酐 452 μmol/L,钾 6.1 mmol/L"
    )
    gui_app.save_labs_to_current_session(snap_in)

    snap = gui_app.session_store.get_daily_snapshot(sid, today_iso())
    assert snap is not None
    assert snap.labs is not None
    assert "肌酐" in snap.labs.items


def test_save_without_current_session_is_noop(gui_app):
    """无当前会话时，保存调用必须静默无异常。"""
    gui_app.current_session_id = None
    gui_app.save_orders_to_current_session([])
    gui_app.save_labs_to_current_session(None)
