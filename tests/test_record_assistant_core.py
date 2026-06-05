from pathlib import Path

from core.export_word import export_text_to_docx, export_text_to_txt
from core.formula_engine import FormulaEngine
from core.lab_engine import LabEngine
from core.order_engine import OrderEngine
from core.patient_context import PatientContext
from core.qc_checker import QCChecker
from core.renderer import RecordRenderer


LAB_SAMPLE = """
血红蛋白 92 g/L ↓
白蛋白：31.2 g/L L
钾 3.2 mmol/L 3.5-5.5
CRP 56.8 mg/L ↑
癌胚抗原 CEA 8.9 ng/mL H
""".strip()


def make_context():
    ctx = PatientContext()
    ctx.patient_basic.name = "张三"
    ctx.patient_basic.gender = "男"
    ctx.patient_basic.age = "65岁"
    ctx.patient_basic.bed_no = "12"
    ctx.patient_basic.hospital_no = "H001"
    ctx.patient_basic.admission_date = "2026-05-17"
    ctx.history.chief_complaint = "结肠癌术后乏力纳差1月"
    ctx.history.present_illness = "患者2024年发现结肠恶性肿瘤并行手术治疗，近1月乏力、纳差、腹胀，为进一步中西医结合治疗入院。"
    ctx.history.raw_text = "主诉：结肠癌术后乏力纳差1月\n现病史：患者2024年发现结肠恶性肿瘤并行手术治疗。"
    ctx.tcm_observation.tongue = "淡"
    ctx.tcm_observation.coating = "薄白"
    ctx.tcm_observation.pulse = "弦细"
    ctx.exam.physical_exam = "神清，精神可，腹软，无明显压痛。"
    ctx.labs_raw = LAB_SAMPLE
    ctx.orders_raw = "头孢哌酮舒巴坦 抗感染；泮托拉唑 护胃；吗啡 止痛；白蛋白 营养支持；氯化钾 补钾；中药汤剂"
    ctx.diagnosis.western_diagnoses = ["结肠恶性肿瘤术后", "肿瘤相关贫血", "低蛋白血症", "低钾血症"]
    ctx.diagnosis.tcm_diagnosis = "癌病"
    ctx.diagnosis.tcm_syndrome = "脾虚气滞证"
    ctx.treatment.tcm_formula_raw = "黄芪30g 党参15g 白术12g 茯苓15g 陈皮6g 半夏9g 甘草6g"
    ctx.daily_status.symptoms_today = "乏力较前稍缓解，仍纳差、腹胀"
    ctx.daily_status.vital_signs = "生命体征平稳"
    ctx.daily_status.physical_exam_today = "腹软，无明显压痛"
    ctx.daily_status.treatment_response = "经治疗后症状较前稍改善"
    return ctx


def test_lab_engine_handles_messy_sample():
    analysis = LabEngine().analyze(LAB_SAMPLE)
    names = [it.canonical_name for it in analysis.items]

    assert "血红蛋白" in names
    assert "白蛋白" in names
    assert "钾" in names
    assert "C反应蛋白" in names
    assert "癌胚抗原" in names
    assert "血红蛋白92g/L降低，考虑轻度贫血" in analysis.abnormal_summary
    assert "白蛋白31.2g/L降低" in analysis.abnormal_summary
    assert "血钾3.2mmol/L降低，提示低钾血症" in analysis.abnormal_summary
    assert "CRP56.8mg/L升高" in analysis.abnormal_summary
    assert "CEA8.9ng/mL升高" in analysis.abnormal_summary


def test_lab_engine_reports_multi_date_trend():
    text = "2026-05-01 血红蛋白 105 g/L\n2026-05-03 血红蛋白 92 g/L ↓\n2026-05-05 血红蛋白 88 g/L ↓"
    analysis = LabEngine().analyze(text)
    assert "血红蛋白连续下降" in analysis.trend_summary


def test_lab_engine_handles_ocr_style_multi_instrument_sample():
    text = """
    2026-03-06凝血仪SYNTH100:＃凝血酶原时间12.5s↑，＃纤维蛋白原3.95g/L↑，＃纤维蛋白（原）降解产物11.4ug/mL↑，D-二聚体4.67mg/LFEU↑，＃抗凝血酶81.9％，＃凝血酶时间19.1s；
    2026-03-06生化仪（VITROS350）:＃血淀粉酶145.0UL↑，＃钙2.03mmolL1，肾小球滤过率87.41ml/mim/1.73m21，＃氯112.3mmoL↑，＃尿素12.15mmoL↑，＃白蛋白24.2g/L1，＃天冬氨酸氨基转移酶44.0UL↑，＃脂肪酶417UL↑，＃总蛋白57.0g/L1，胆碱酯酶3293UL↓，＃肌配酐55.7umol/L，＃丙氨酸氨基转移酶17U/L，＃y-谷氨酰基转移酶21U/L，＃葡萄糖3.87mmoL1；
    2026-03-06血球仪（XN100）:＃C-反应蛋白17.91mg/L↑，＃降钙素原0.086ng/ml↑，＃血清淀粉样蛋白A24.28mg/L↑，＃血红蛋白量75g/L1；
    2026-03-06尿液流水线（UF100）:红细胞106.0/u17，白细胞523.7/u1↑，＃尿白细胞酯酶3＋1，＃尿亚硝酸盐＋↑，＃尿蛋白质1＋↑，＃尿隐血1＋1；
    2026-03-06 TESMII100:＃B型钠尿肽45.77pg/ml；
    """
    analysis = LabEngine().analyze(text)
    names = {it.canonical_name for it in analysis.items}

    assert {"凝血酶原时间", "纤维蛋白原", "纤维蛋白原降解产物", "D-二聚体"} <= names
    assert {"淀粉酶", "钙", "氯", "尿素", "白蛋白", "脂肪酶", "胆碱酯酶", "肌酐", "血糖"} <= names
    assert {"C反应蛋白", "降钙素原", "血清淀粉样蛋白A", "血红蛋白"} <= names
    assert {"尿红细胞", "尿白细胞", "尿白细胞酯酶", "尿亚硝酸盐", "尿蛋白", "尿隐血", "B型利钠肽"} <= names
    assert "D-二聚体4.67mg/LFEU升高" in analysis.abnormal_summary
    assert "纤维蛋白原3.95" not in analysis.abnormal_summary
    assert "PT12.5" not in analysis.abnormal_summary
    assert "白蛋白24.2g/L明显降低" in analysis.abnormal_summary
    assert "血红蛋白75g/L降低，考虑中度贫血" in analysis.abnormal_summary
    assert "尿白细胞酯酶、亚硝酸盐阳性" in analysis.abnormal_summary
    assert "血淀粉酶145U/L升高、脂肪酶417U/L升高" in analysis.abnormal_summary
    assert "本次未见尿淀粉酶，建议补查尿淀粉酶" in analysis.abnormal_summary
    assert "AST44U/L升高" in analysis.abnormal_summary
    assert "药物" in analysis.abnormal_summary
    assert "化疗" in analysis.abnormal_summary
    assert "脂肪肝" in analysis.abnormal_summary
    assert "尿白细胞/尿红细胞及尿蛋白异常" in analysis.abnormal_summary
    assert "红细胞计数升高" not in analysis.abnormal_summary
    assert "PCT未明显升高" in analysis.abnormal_summary
    assert "降钙素原升高" not in analysis.abnormal_summary
    assert "eGFR87.41" not in analysis.abnormal_summary
    assert "肌红蛋白88.49" not in analysis.abnormal_summary


def test_lab_engine_detects_low_albumin_without_flag_and_pancreatic_context():
    text = "白蛋白24.4g/L，血淀粉酶145U/L，脂肪酶417U/L"
    analysis = LabEngine().analyze(text)

    assert any(it.canonical_name == "白蛋白" and it.status == "low" for it in analysis.abnormal_items)
    assert any(it.canonical_name == "淀粉酶" and it.status == "high" for it in analysis.abnormal_items)
    assert "白蛋白24.4g/L明显降低" in analysis.abnormal_summary
    assert "血淀粉酶145U/L升高、脂肪酶417U/L升高" in analysis.abnormal_summary
    assert "本次未见尿淀粉酶，建议补查尿淀粉酶" in analysis.abnormal_summary


def test_lab_engine_liver_pattern_checks_bilirubin_and_common_causes():
    text = "丙氨酸氨基转移酶90U/L，天冬氨酸氨基转移酶86U/L，谷氨酰转肽酶65U/L"
    analysis = LabEngine().analyze(text)

    assert "本次未见总胆红素及直接胆红素结果，建议补查胆红素分型" in analysis.abnormal_summary
    assert "药物" in analysis.abnormal_summary
    assert "化疗" in analysis.abnormal_summary
    assert "靶向" in analysis.abnormal_summary
    assert "免疫治疗" in analysis.abnormal_summary
    assert "脂肪肝" in analysis.abnormal_summary
    assert "胆道梗阻" in analysis.abnormal_summary


def test_lab_engine_filters_orders_when_paste_is_mixed():
    text = """
    2026-03-06生化仪:白蛋白24.4g/L，血淀粉酶145U/L，脂肪酶417U/L；
    氯化钠注射液（250ml）250mlqd静脉点滴；盐酸雷尼替丁注射液50mgq12h静脉点滴；头孢替安1gq12h静脉点滴
    """
    analysis = LabEngine().analyze(text)
    names = {it.canonical_name for it in analysis.items}

    assert "白蛋白" in names
    assert "淀粉酶" in names
    assert "脂肪酶" in names
    assert all("注射液" not in it.raw_name for it in analysis.items)
    assert "氯化钠注射液" not in analysis.trend_summary


def test_lab_engine_does_not_trend_same_day_duplicate_urine_items():
    text = "2026-03-06尿液流水线（UF100）:红细胞106.0/u17，尿镜检红细胞10-15/HP↑，白细胞523.7/u1↑"
    analysis = LabEngine().analyze(text)

    assert "动态复查提示" not in analysis.trend_summary


def test_lab_engine_generated_four_day_trends_for_realistic_followup():
    text = """
    2026-03-06 血红蛋白 75 g/L ↓，白蛋白24.2g/L↓，C-反应蛋白17.91mg/L↑，D-二聚体4.67mg/LFEU↑
    2026-03-08 血红蛋白 78 g/L ↓，白蛋白26.5g/L↓，C反应蛋白40.2mg/L↑，D-二聚体5.20mg/LFEU↑
    2026-03-10 血红蛋白 82 g/L ↓，白蛋白28.8g/L↓，C反应蛋白30.0mg/L↑，D-二聚体3.10mg/LFEU↑
    2026-03-12 血红蛋白 88 g/L ↓，白蛋白31.2g/L↓，C反应蛋白18.0mg/L↑，D-二聚体2.10mg/LFEU↑
    """
    analysis = LabEngine().analyze(text)

    assert "血红蛋白连续升高，持续异常" in analysis.trend_summary
    assert "白蛋白连续升高，持续异常" in analysis.trend_summary
    assert "C反应蛋白总体升高，期间有波动，持续异常" in analysis.trend_summary
    assert "D-二聚体总体下降，期间有波动，持续异常" in analysis.trend_summary


def test_order_engine_only_uses_present_orders():
    text = "头孢哌酮舒巴坦 抗感染\n泮托拉唑 护胃\n吗啡 止痛\n白蛋白 营养支持\n氯化钾 补钾\n中药汤剂"
    summary = OrderEngine().analyze(text).treatment_summary

    assert "抗感染" in summary
    assert "护胃抑酸" in summary
    assert "止痛" in summary
    assert "营养支持" in summary
    assert "纠正电解质紊乱" in summary
    assert "中医辨证" in summary
    assert "抗凝" not in summary


def test_order_engine_handles_long_ocr_like_oncology_orders():
    text = """
    缬沙坦氨氯地平片80mg:5mgqdpo（自备）；（谈）康艾注射液（10ml）6支（60mlmd静脉点滴）；复方氨基酸注射液（18AA-V-SF）1瓶（250mlmd静脉点滴）；人血白蛋白（意大利）1瓶（10gmd静脉点滴）；（国）呋塞米注射液（带）1支（20mgmd静推）；（市）二羟丙茶碱注射液1支（0.25gmd静推）；（市）盐酸氨溴索注射液（带）1支（30mgmd静推）；（市）注射用盐酸头孢替安（带）1gq12h静脉点滴；（国）氯化钾颗粒（带）15gnd口服；
    （国）盐酸雷尼替丁注射液50mgq12h静脉点滴；（国）中/长链脂肪乳注射液（C6-24）250mlqd静脉点滴；（国）盐酸莫西沙星氯化钠注射液250mlqd静脉点滴；（谈）注射用亚胺培南西司他丁钠氯化钠注射液100mlq8h静脉点滴；（国）（华阳）维生素K1注射液10mgqd肌肉注射；（国）葡萄糖酸钙注射液（带）1gqd静推；托拉塞米注射液（带）10mgqd静推；（国）地塞米松磷酸钠注射液（带）2.5mgqd静推；（国）盐酸多巴胺注射液（带）2支（200mgmd静推）；（国）重酒石酸间羟胺注射液（价高）2支（20mgmd静推）
    """
    analysis = OrderEngine().analyze(text)
    labels = {c.label for c in analysis.categories}

    assert {"抗感染", "护胃", "营养支持", "纠正电解质紊乱", "中医辨证治疗"} <= labels
    assert {"化痰祛痰", "脱水利尿", "平喘改善呼吸道症状", "循环支持", "止血及凝血功能支持", "糖皮质激素抗炎减轻水肿"} <= labels
    assert "抗凝" not in labels
    assert "循环支持" in analysis.treatment_summary


def test_formula_engine_generates_course_style_explanation():
    result = FormulaEngine().analyze(
        "黄芪30g 党参15g 白术12g 茯苓15g 陈皮6g 半夏9g 甘草6g",
        syndrome="脾虚气滞证",
    )

    assert ("黄芪", "30", "g") in result.herbs
    assert "中药以益气健脾、理气和中为法" in result.concise_explanation
    assert "黄芪、党参补益脾肺之气" in result.concise_explanation
    assert "白术、茯苓健脾渗湿" in result.concise_explanation
    assert "陈皮、半夏理气化痰和胃" in result.concise_explanation
    assert "甘草调和诸药" in result.concise_explanation


def test_renderer_outputs_required_document_sections():
    renderer = RecordRenderer()
    ctx = make_context()

    first = renderer.render("first_course", ctx)
    assert "病例特点" in first
    assert "中医辨病辨证依据" in first
    assert "西医诊断依据" in first
    assert "中医鉴别诊断" in first
    assert "西医鉴别诊断" in first
    assert "诊疗计划" in first

    chief = renderer.render("first_chief_round", ctx)
    assert "主任医师查房" in chief
    assert "病情分析" in chief
    assert "当前主要矛盾" in chief
    assert "中西医结合治疗思路" in chief
    assert "下级医师" in chief
    assert "风险提示" in chief
    assert "预后判断" in chief

    routine = renderer.render("routine_attending_round", ctx)
    assert "今日主治医师查房" in routine
    assert "今日症状变化" not in routine  # output should be narrative, not an internal field name
    assert "继续观察" in routine


def test_qc_reminders_are_non_blocking():
    ctx = PatientContext()
    ctx.diagnosis.tcm_syndrome = "脾虚气滞证"
    reminders = QCChecker().check("first_course", "首次住院病程记录\n病例特点", ctx)

    assert any("中医辨病辨证依据" in r for r in reminders)
    assert any("舌脉" in r for r in reminders)
    assert isinstance(QCChecker().format(reminders), str)


def test_export_txt_and_word(tmp_path):
    txt_path = tmp_path / "out.txt"
    docx_path = tmp_path / "out.docx"

    export_text_to_txt(str(txt_path), "测试文本")
    export_text_to_docx(str(docx_path), "测试文本", title="测试")

    assert txt_path.read_text(encoding="utf-8") == "测试文本"
    assert docx_path.exists()
    assert docx_path.stat().st_size > 0


def test_static_scan_has_no_network_client_imports():
    root = Path(__file__).resolve().parents[1]
    banned = ["req" + "uests", "htt" + "px", "ope" + "nai", "urllib." + "request"]
    paths = [root / "main.py", root / "record_assistant_tab.py", root / "app.py"] + list((root / "core").glob("*.py"))
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for token in banned:
            assert token not in text
