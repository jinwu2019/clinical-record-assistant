from pathlib import Path

from core.order_batch import build_order_scenarios, run_order_batch
from core.order_engine import OrderEngine


def test_order_batch_has_fifty_scenarios():
    scenarios = build_order_scenarios()

    assert len(scenarios) == 50
    assert scenarios[0].scenario_id == "O01"
    assert scenarios[-1].scenario_id == "O50"


def test_order_batch_all_scenarios_pass(tmp_path):
    result = run_order_batch(str(tmp_path / "order_50"))

    assert result["success"] is True
    assert result["scenario_count"] == 50
    assert all(item["passed"] for item in result["scenarios"])
    assert Path(result["markdown_path"]).exists()
    assert Path(result["docx_path"]).exists()


def test_plain_solvent_does_not_become_electrolyte_or_nutrition():
    analysis = OrderEngine().analyze("氯化钠注射液100mlqd静脉点滴；5%葡萄糖注射液250mlqd静脉点滴")

    assert "补液及维持静脉通路" in analysis.treatment_summary
    assert "纠正电解质紊乱" not in analysis.treatment_summary
    assert "营养支持" not in analysis.treatment_summary


def test_newline_order_export_is_split():
    text = "注射用头孢替安1gq12h静脉点滴\n盐酸雷尼替丁50mgq12h静推\n复方氨基酸250mlqd静脉点滴\n氯化钾1g口服"
    analysis = OrderEngine().analyze(text)

    assert analysis.parsed_count >= 4
    assert "抗感染" in analysis.treatment_summary
    assert "护胃抑酸" in analysis.treatment_summary
    assert "营养支持" in analysis.treatment_summary
    assert "纠正电解质紊乱" in analysis.treatment_summary

