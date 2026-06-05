"""
LabAnalyzer 的 golden 基线测试。
"""
from core.lab_analyzer import LabAnalyzer


SAMPLE_AKI = "肌酐 452 μmol/L,尿素 28 mmol/L,钾 6.1 mmol/L,二氧化碳 17 mmol/L,血红蛋白 72 g/L"

SAMPLE_NORMAL = "肌酐 80 μmol/L,钾 4.2 mmol/L,血红蛋白 135 g/L"

SAMPLE_ALIAS = "crp 45 mg/L, hgb 72 g/L, k 6.2 mmol/L"


def test_aki_pattern_detected():
    """经典 AKI 组合应被识别，建议段包含关键处理。"""
    a = LabAnalyzer()
    report = a.analyze(SAMPLE_AKI)

    assert "检验结果提示" in report
    assert "肌酐" in report
    assert "钾" in report
    assert "血红蛋白" in report
    # 应给出临床综合判断
    assert "肾" in report or "AKI" in report or "急性" in report


def test_analyze_with_triggers_returns_tuple():
    """analyze_with_triggers 返回 (report, trigger_str)。"""
    a = LabAnalyzer()
    report, triggers = a.analyze_with_triggers(SAMPLE_AKI)

    assert isinstance(report, str)
    assert isinstance(triggers, str)
    assert "触发要素" in triggers
    # 危急值钾应在触发要素中
    assert "钾" in triggers or "6.1" in triggers


def test_normal_values_give_benign_message():
    """全部正常时应给出无明显异常的提示。"""
    a = LabAnalyzer()
    report = a.analyze(SAMPLE_NORMAL)
    assert "无明显" in report or "正常范围" in report


def test_alias_resolution():
    """英文别名（crp/hgb/k）应被识别。"""
    a = LabAnalyzer()
    report = a.analyze(SAMPLE_ALIAS)
    # 应识别到至少一个指标
    assert ("C反应蛋白" in report or "CRP" in report or
            "血红蛋白" in report or "钾" in report)


def test_empty_input_returns_hint():
    """空输入返回友好提示。"""
    a = LabAnalyzer()
    report = a.analyze("")
    assert "未能解析" in report or "提示" in report


def test_triggers_limited_to_six():
    """触发要素最多 6 条。"""
    many = ",".join([
        "肌酐 452 μmol/L",
        "尿素 28 mmol/L",
        "钾 6.1 mmol/L",
        "钠 120 mmol/L",
        "二氧化碳 17 mmol/L",
        "血红蛋白 50 g/L",
        "白蛋白 18 g/L",
        "ALT 500 U/L",
    ])
    a = LabAnalyzer()
    _, triggers = a.analyze_with_triggers(many)
    # 粗略计数触发条目（用逗号分隔）
    body = triggers.replace("触发要素：", "").strip()
    if body and body != "无明显异常":
        assert len(body.split("，")) <= 6
