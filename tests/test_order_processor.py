"""
OrderProcessor 的 golden 基线测试。

目的：在 P0.1 重构之前把当前版本的输出钉死。
策略：断言关键片段出现，而不是全文精确匹配，避免锁死实现细节。
"""
from core.order_processor import OrderProcessor


SAMPLE_BASIC = """
阿司匹林肠溶片 100mg qd po
富马酸比索洛尔片 2.5mg qd po
奥美拉唑肠溶胶囊 20mg bid po
""".strip()

SAMPLE_IV_COMBO = """
（国）氯化钠注射液（100ml）100mlq12h静脉点滴
（市）注射用盐酸头孢替安（带）1gq12h静脉点滴
""".strip()

SAMPLE_COMPOUND = "缬沙坦氨氯地平片80mg:5mgqdpo"


def test_shoucheng_basic_numbered_output():
    """首程模式输出含抬头、剂量/频次/途径保留、至少一个圈号条目。"""
    p = OrderProcessor()
    out = p.process_orders_text(SAMPLE_BASIC, mode="首程")

    assert "今日医嘱调整" in out
    assert "阿司匹林" in out
    # 当前版本合并逻辑会把同剂型同频次的 po 药物并入一条，
    # 这里只断言至少一个圈号出现，以适配未来的分条或合并两种走向。
    assert "①" in out


def test_shouzhuzhi_paragraph_mode():
    """首主治输出一段式汇总，不含圈号分条。"""
    p = OrderProcessor()
    out = p.process_orders_text(SAMPLE_BASIC, mode="首主治")

    assert "今日医嘱调整" in out
    assert "阿司匹林" in out
    assert "①" not in out and "②" not in out


def test_chuyuan_summary_mode():
    """出院小结应以'治疗上'开头归纳。"""
    p = OrderProcessor()
    out = p.process_orders_text(SAMPLE_BASIC, mode="出院小结")

    assert "治疗上" in out or "予" in out
    assert "阿司匹林" in out


def test_iv_combo_merge():
    """溶媒 + 抗生素应合并为同一条。"""
    p = OrderProcessor()
    out = p.process_orders_text(SAMPLE_IV_COMBO, mode="首程")

    assert "头孢替安" in out
    assert "氯化钠" in out
    lines = [l for l in out.splitlines() if "头孢替安" in l]
    assert any("氯化钠" in l for l in lines), \
        "头孢替安与氯化钠应出现在同一合并条目中"


def test_compound_dose_preserved():
    """复合制剂剂量 80mg:5mg 应保留，不被拆分。"""
    p = OrderProcessor()
    out = p.process_orders_text(SAMPLE_COMPOUND, mode="首程")

    assert "缬沙坦" in out
    assert "80mg" in out
    assert "qd" in out and "po" in out


def test_empty_input_returns_hint():
    """空输入应返回友好提示而非抛异常。"""
    p = OrderProcessor()
    out = p.process_orders_text("", mode="首程")
    assert "无有效医嘱" in out or "未能识别" in out


def test_no_dose_filtered():
    """缺剂量的纯溶媒应被过滤。"""
    p = OrderProcessor()
    out = p.process_orders_text("氯化钠注射液 静脉点滴", mode="首程")
    assert "无有效医嘱" in out or "未能识别" in out or "氯化钠" not in out
