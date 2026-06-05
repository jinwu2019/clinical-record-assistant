import ast
import socket
from pathlib import Path

import pytest

from core.formula_engine import FormulaEngine
from core.clinical_batch import build_clinical_scenarios, run_clinical_batch
from core.lab_engine import LabEngine
from core.offline_smoke import run_offline_smoke
from core.order_engine import OrderEngine
from core.patient_context import PatientContext
from core.qc_checker import QCChecker
from core.quick_input import split_quick_input
from core.renderer import RecordRenderer


def _base_context():
    ctx = PatientContext()
    ctx.history.chief_complaint = "胃癌术后乏力纳差1月"
    ctx.history.present_illness = "患者既往胃癌术后，近期乏力、纳差、腹胀，为进一步中西医结合治疗入院。"
    ctx.exam.physical_exam = "神清，精神可，腹软，无明显压痛。"
    ctx.diagnosis.western_diagnoses = ["胃恶性肿瘤术后", "肿瘤相关贫血", "低蛋白血症"]
    ctx.diagnosis.tcm_diagnosis = "癌病"
    ctx.diagnosis.tcm_syndrome = "脾虚气滞证"
    ctx.tcm_observation.tongue = "淡"
    ctx.tcm_observation.coating = "薄白"
    ctx.tcm_observation.pulse = "弦细"
    ctx.labs_raw = "血红蛋白82g/L↓，白蛋白28g/L↓，CRP38mg/L↑"
    ctx.orders_raw = "头孢替安1gq12h静脉点滴；人血白蛋白10g静脉点滴；氯化钾1g口服"
    ctx.treatment.tcm_formula_raw = "黄芪30g 党参15g 白术12g 茯苓15g 陈皮6g 半夏9g 甘草6g"
    ctx.daily_status.symptoms_today = "乏力、纳差，腹胀较前稍缓解"
    ctx.daily_status.vital_signs = "生命体征平稳"
    ctx.daily_status.physical_exam_today = "腹软，无压痛"
    return ctx


@pytest.mark.parametrize(
    "name,text,expected,forbidden",
    [
        (
            "低蛋白合并胰腺酶",
            "白蛋白24.4g/L，总蛋白57g/L，胆碱酯酶3293U/L↓，血淀粉酶145U/L，脂肪酶417U/L",
            ["低蛋白血症", "血淀粉酶145U/L升高", "本次未见尿淀粉酶"],
            ["PCT", "动态复查提示"],
        ),
        (
            "肝损伤鉴别",
            "ALT90U/L，AST86U/L，GGT65U/L",
            ["补查胆红素分型", "药物性肝损伤", "化疗", "脂肪肝", "胆道梗阻"],
            ["尿路感染"],
        ),
        (
            "尿路感染线索",
            "CRP56mg/L↑，PCT0.086ng/ml↑，尿白细胞酯酶3+，尿亚硝酸盐+，尿白细胞523/uL↑",
            ["PCT未明显升高", "尿路感染可能", "尿培养及药敏"],
            ["降钙素原升高"],
        ),
        (
            "小细胞低色素贫血",
            "血红蛋白75g/L，平均红细胞体积74.7fL，平均红细胞血红蛋白含量21.4pg，红细胞分布宽度CV19.1%",
            ["中度贫血", "小细胞低色素", "铁蛋白"],
            ["重度贫血"],
        ),
        (
            "凝血纤溶活化",
            "凝血酶原时间12.5s↑，纤维蛋白原3.95g/L↑，FDP11.4ug/mL↑，D-二聚体4.67mg/LFEU↑",
            ["FDP11.4ug/mL升高", "D-二聚体4.67mg/LFEU升高", "凝血纤溶系统活化"],
            ["PT12.5", "纤维蛋白原3.95"],
        ),
        (
            "肿瘤标志物",
            "CEA8.9ng/mL，CA19988U/mL，AFP3ng/mL",
            ["CEA8.9ng/mL升高", "CA19-988U/mL升高", "既往动态变化"],
            ["AFP3"],
        ),
        (
            "肾前性尿素升高",
            "尿素12.15mmol/L，肌酐55.7umol/L，钾4.7mmol/L",
            ["尿素12.15mmol/L升高而肌酐未见同步升高", "肾前性因素"],
            ["高钾血症"],
        ),
        (
            "电解质和校正钙",
            "白蛋白24.2g/L，钙2.03mmol/L，氯112.3mmol/L",
            ["血钙2.03mmol/L降低", "校正血钙或查离子钙", "氯112.3mmol/L升高"],
            ["低钾血症"],
        ),
        (
            "多日趋势",
            "2026-03-06 血红蛋白75g/L\n2026-03-08 血红蛋白80g/L\n2026-03-10 血红蛋白86g/L",
            ["血红蛋白连续升高"],
            [],
        ),
        (
            "同日尿检不生成趋势",
            "2026-03-06尿液流水线:红细胞106/uL，尿镜检红细胞10/HP↑，白细胞523/uL↑",
            ["尿白细胞/尿红细胞"],
            ["动态复查提示"],
        ),
    ],
)
def test_ten_clinical_lab_scenarios(name, text, expected, forbidden):
    analysis = LabEngine().analyze(text)
    combined = analysis.abnormal_summary + analysis.trend_summary
    for token in expected:
        assert token in combined, name
    for token in forbidden:
        assert token not in combined, name


def test_user_ocr_single_line_multi_item_lab_is_split_and_interpreted():
    text = (
        "2026-03-06生化仪（VITROS350）:＃血淀粉酶145.0UL↑，＃钙2.03mmolL1，"
        "肾小球滤过率87.41ml/mim/1.73m21，＃氯112.3mmoL↑，＃尿素12.15mmoL↑，"
        "＃白蛋白24.2g/L1，＃天冬氨酸氨基转移酶44.0UL↑，＃脂肪酶417UL↑，"
        "＃总蛋白57.0g/L1，胆碱酯酶3293UL↓，血氨8.7umoUL1，＃钾4.7mmoUL，"
        "＃肌酐55.7umol/L，＃丙氨酸氨基转移酶17U/L，＃y-谷氨酰基转移酶21U/L；\n"
        "2026-03-06血球仪（XN100）:＃C-反应蛋白17.91mg/L↑，＃降钙素原0.086ng/ml↑，"
        "＃血清淀粉样蛋白A24.28mg/L↑，＃血红蛋白量75g/L1，＃平均红细胞体积74.7fL1，"
        "＃平均红细胞血红蛋白含量21.4pg↓，红细胞分布宽度CV19.1％↑；\n"
        "2026-03-06尿液流水线（UF100）:＃尿白细胞酯酶3＋1，＃尿亚硝酸盐＋↑，"
        "＃尿蛋白质1＋↑，＃尿隐血1＋1，白细胞523.7/u1↑，尿微量白蛋白94.36mg/L↑；"
    )
    analysis = LabEngine().analyze(text)
    combined = analysis.abnormal_summary + analysis.system_summary

    assert len(analysis.items) >= 25
    assert "白蛋白24.2g/L明显降低" in combined
    assert "血淀粉酶145U/L升高" in combined
    assert "脂肪酶417U/L升高" in combined
    assert "本次未见尿淀粉酶" in combined
    assert "AST44U/L升高" in combined
    assert "补查胆红素分型" in combined
    assert "PCT未明显升高" in combined
    assert "降钙素原升高" not in combined
    assert "eGFR87.41" not in combined


def test_quick_paste_splits_mixed_clinical_content():
    text = """
    主诉：胃癌术后乏力纳差1月
    现病史：患者胃癌术后，近1月乏力、纳差、腹胀。
    2026-03-06生化仪:白蛋白24.2g/L，血淀粉酶145U/L，脂肪酶417U/L
    头孢替安1gq12h静脉点滴；人血白蛋白10g静脉点滴
    黄芪30g 党参15g 白术12g 茯苓15g 陈皮6g 半夏9g 甘草6g
    """
    sections = split_quick_input(text)

    assert "主诉" in sections.history
    assert "白蛋白24.2" in sections.labs
    assert "头孢替安" in sections.orders
    assert "黄芪30g" in sections.formula


def test_minimal_context_generates_five_documents_and_qc_without_network(monkeypatch):
    def fail_socket(*args, **kwargs):
        raise AssertionError("network should not be used during document generation")

    monkeypatch.setattr(socket, "socket", fail_socket)
    renderer = RecordRenderer()
    ctx = _base_context()
    outputs = {kind: renderer.render(kind, ctx) for kind in (
        "admission_history",
        "first_course",
        "first_attending_round",
        "first_chief_round",
        "routine_attending_round",
    )}

    assert "首次住院病程记录" in outputs["first_course"]
    assert "中医辨病辨证依据" in outputs["first_course"]
    assert "主任医师查房" in outputs["first_chief_round"]
    assert "预后判断" in outputs["first_chief_round"]
    assert "今日主治医师查房" in outputs["routine_attending_round"]
    assert "JSON" not in "\n".join(outputs.values())

    reminders = QCChecker().check("first_course", outputs["first_course"], ctx)
    assert isinstance(reminders, list)


def test_packaged_offline_smoke_flow(tmp_path):
    result = run_offline_smoke(str(tmp_path / "smoke"))

    assert result["success"] is True
    assert result["checks"]["five_documents_generated"] is True
    assert result["checks"]["docx_exported"] is True
    assert result["checks"]["sqlite_saved_loaded"] is True
    assert "白蛋白24.2g/L明显降低" in result["lab_summary_preview"]
    assert "抗感染" in result["order_summary"]
    assert Path(result["txt_path"]).exists()
    assert Path(result["docx_path"]).exists()


def test_clinical_batch_runs_ten_doctor_scenarios_offline(tmp_path):
    scenarios = build_clinical_scenarios()
    result = run_clinical_batch(str(tmp_path / "clinical_batch"))

    assert len(scenarios) == 10
    assert result["success"] is True
    assert result["scenario_count"] == 10
    assert all(item["passed"] for item in result["scenarios"])
    assert any("胃癌术后低蛋白" in item["title"] for item in result["scenarios"])
    assert any("资料极少" in item["title"] for item in result["scenarios"])
    assert Path(result["markdown_path"]).exists()
    assert Path(result["docx_path"]).exists()
    assert "白蛋白24.2g/L明显降低" in Path(result["markdown_path"]).read_text(encoding="utf-8")


def test_order_formula_and_no_hallucinated_anticoagulation():
    orders = "头孢替安1gq12h静脉点滴；泮托拉唑40mgqd静脉点滴；白蛋白10g静脉点滴；氯化钾1g口服；中药汤剂"
    order_summary = OrderEngine().analyze(orders).treatment_summary
    formula = FormulaEngine().analyze(
        "黄芪30g 党参15g 白术12g 茯苓15g 陈皮6g 半夏9g 甘草6g",
        syndrome="脾虚气滞证",
    ).concise_explanation

    assert "抗感染" in order_summary
    assert "护胃" in order_summary
    assert "纠正电解质紊乱" in order_summary
    assert "抗凝" not in order_summary
    assert "益气健脾" in formula


def test_source_parses_as_python38_compatible():
    root = Path(__file__).resolve().parents[1]
    paths = [root / "main.py", root / "record_assistant_tab.py"]
    paths += list((root / "core").glob("*.py"))
    paths += list((root / "utils").glob("*.py"))
    for path in paths:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 8))
