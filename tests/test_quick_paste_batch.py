from pathlib import Path

from core.quick_input import split_quick_input
from core.quick_paste_batch import build_quick_paste_scenarios, run_quick_paste_batch


def test_quick_paste_batch_has_fifty_clinical_scenarios():
    scenarios = build_quick_paste_scenarios()

    assert len(scenarios) == 50
    assert scenarios[0].scenario_id == "Q01"
    assert scenarios[-1].scenario_id == "Q50"


def test_quick_paste_batch_all_scenarios_pass(tmp_path):
    result = run_quick_paste_batch(str(tmp_path / "quick_paste_50"))

    assert result["success"] is True
    assert result["scenario_count"] == 50
    assert all(item["passed"] for item in result["scenarios"])
    assert Path(result["markdown_path"]).exists()
    assert Path(result["docx_path"]).exists()


def test_quick_paste_handles_single_line_clinical_mixture():
    text = (
        "主诉：肺癌治疗后发热3天；化验：CRP86mg/L↑，PCT1.2ng/ml↑；"
        "医嘱：哌拉西林他唑巴坦4.5gq8h静脉点滴；"
        "方药：黄芪30g 白术12g 茯苓15g 甘草6g；"
        "今日患者咳嗽较前减轻，生命体征平稳。"
    )
    sections = split_quick_input(text)

    assert "肺癌治疗后" in sections.history
    assert "CRP86" in sections.labs
    assert "哌拉西林" in sections.orders
    assert "黄芪30g" in sections.formula
    assert "咳嗽较前减轻" in sections.daily


def test_quick_paste_keeps_patent_medicine_as_order_not_formula():
    sections = split_quick_input("医嘱：归脾合剂15mltid口服；康艾注射液60mlqd静脉点滴。")

    assert "归脾合剂" in sections.orders
    assert "康艾注射液" in sections.orders
    assert "归脾合剂" not in sections.formula

