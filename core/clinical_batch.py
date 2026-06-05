"""Batch clinical acceptance scenarios for offline verification."""
from __future__ import annotations

import json
import os
import socket
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Dict, List

from core.export_word import export_text_to_docx, export_text_to_txt
from core.formula_engine import FormulaEngine
from core.lab_engine import LabEngine
from core.order_engine import OrderEngine
from core.patient_context import PatientContext
from core.qc_checker import QCChecker
from core.renderer import RecordRenderer


DOC_KINDS = [
    "admission_history",
    "first_course",
    "first_attending_round",
    "first_chief_round",
    "routine_attending_round",
]


DOC_LABELS = {
    "admission_history": "入院病史",
    "first_course": "首次住院病程记录",
    "first_attending_round": "首次主治医师查房记录",
    "first_chief_round": "首次主任医师查房记录",
    "routine_attending_round": "常规主治医师查房记录",
}


@dataclass
class ClinicalScenario:
    scenario_id: str
    title: str
    focus: str
    ctx: PatientContext
    expected_tokens: List[str]
    forbidden_tokens: List[str]
    usability_note: str


@contextmanager
def _network_disabled():
    original_socket = socket.socket
    original_create_connection = socket.create_connection

    def fail_socket(*args, **kwargs):
        raise RuntimeError("clinical batch test forbids network sockets")

    socket.socket = fail_socket
    socket.create_connection = fail_socket
    try:
        yield
    finally:
        socket.socket = original_socket
        socket.create_connection = original_create_connection


def _base_ctx(
    name: str,
    gender: str,
    age: str,
    chief_complaint: str,
    present_illness: str,
    diagnoses: List[str],
    labs: str,
    orders: str,
    formula: str = "黄芪30g 党参15g 白术12g 茯苓15g 陈皮6g 半夏9g 甘草6g",
    syndrome: str = "脾虚气滞证",
) -> PatientContext:
    ctx = PatientContext()
    ctx.patient_basic.name = name
    ctx.patient_basic.gender = gender
    ctx.patient_basic.age = age
    ctx.patient_basic.bed_no = "12"
    ctx.patient_basic.hospital_no = "TEST-{0}".format(name)
    ctx.patient_basic.admission_date = "2026-05-24"
    ctx.patient_basic.record_date = "2026-05-24"
    ctx.history.chief_complaint = chief_complaint
    ctx.history.present_illness = present_illness
    ctx.history.past_history = "既往肿瘤相关治疗史，具体方案以原始病历为准。"
    ctx.exam.physical_exam = "神清，精神一般，心肺查体未见明显急性异常，腹软。"
    ctx.exam.special_exam = "专科查体结合原发肿瘤部位进一步完善。"
    ctx.tcm_observation.appetite = "纳差"
    ctx.tcm_observation.sleep = "一般"
    ctx.tcm_observation.stool = "大便偏干"
    ctx.tcm_observation.tongue = "淡"
    ctx.tcm_observation.coating = "薄白"
    ctx.tcm_observation.pulse = "细弱"
    ctx.diagnosis.tcm_diagnosis = "癌病"
    ctx.diagnosis.tcm_syndrome = syndrome
    ctx.diagnosis.western_diagnoses = diagnoses
    ctx.labs_raw = labs
    ctx.orders_raw = orders
    ctx.treatment.tcm_formula_raw = formula
    ctx.daily_status.symptoms_today = "乏力、纳差，症状较前波动"
    ctx.daily_status.vital_signs = "生命体征平稳"
    ctx.daily_status.physical_exam_today = "腹软，无明显压痛，双下肢无明显水肿"
    ctx.daily_status.treatment_response = "治疗后症状较前略有改善，仍需动态观察"
    return ctx


def build_clinical_scenarios() -> List[ClinicalScenario]:
    scenarios: List[ClinicalScenario] = []

    ctx1 = _base_ctx(
        "胃癌术后低蛋白",
        "女",
        "68岁",
        "胃癌术后乏力、纳差1月",
        "患者既往胃癌术后，近1月乏力、纳差、腹胀，外院提示低蛋白血症，为进一步中西医结合治疗入院。",
        ["胃恶性肿瘤术后", "低蛋白血症", "肿瘤相关贫血", "尿路感染可能"],
        (
            "2026-03-06生化仪:白蛋白24.2g/L1，总蛋白57.0g/L1，胆碱酯酶3293U/L↓，"
            "血淀粉酶145U/L↑，脂肪酶417U/L↑，AST44U/L↑，ALT17U/L，"
            "CRP17.91mg/L↑，PCT0.086ng/ml↑，尿白细胞酯酶3+，尿亚硝酸盐+，尿白细胞523/uL↑，"
            "血红蛋白75g/L，MCV74.7fL，MCH21.4pg，D-二聚体4.67mg/LFEU↑"
        ),
        "头孢替安1gq12h静脉点滴；雷尼替丁50mgq12h静脉点滴；人血白蛋白10g静脉点滴；氯化钾1g口服；康艾注射液60mlqd静脉点滴",
    )
    scenarios.append(ClinicalScenario(
        "S01",
        "胃癌术后低蛋白合并胰酶、尿检异常",
        "真实 OCR/HIS 风格单行多项目检验，重点验证低白蛋白、胰酶联动、PCT 不过度解读、尿路感染线索。",
        ctx1,
        ["白蛋白24.2g/L明显降低", "血淀粉酶145U/L升高", "本次未见尿淀粉酶", "PCT未明显升高", "尿路感染可能", "中度贫血"],
        ["降钙素原升高", "JSON"],
        "临床上这种粘贴最常见，快速粘贴入口可以减少逐项填写；输出要重点提醒医生结合尿培养、胆红素分型、尿淀粉酶复查。",
    ))

    ctx2 = _base_ctx(
        "肺癌感染",
        "男",
        "72岁",
        "肺癌治疗后发热、咳嗽3天",
        "患者肺恶性肿瘤治疗后，3天前出现发热、咳嗽咳痰，伴乏力纳差，入院评估感染及肿瘤相关情况。",
        ["肺恶性肿瘤化疗后", "肺部感染", "肿瘤相关乏力"],
        "2026-05-20 CRP86mg/L↑，PCT1.2ng/ml↑，白细胞12.8×10^9/L↑，中性粒细胞10.1×10^9/L↑；2026-05-24 CRP45mg/L↑，PCT0.35ng/ml，白细胞8.6×10^9/L",
        "哌拉西林他唑巴坦4.5gq8h静脉点滴；氨溴索30mgq12h静推；吸氧；复方氨基酸250mlqd静脉点滴",
        syndrome="正虚毒结证",
    )
    scenarios.append(ClinicalScenario(
        "S02",
        "肺癌治疗后感染复查",
        "验证炎症指标前后趋势、抗感染医嘱、祛痰和营养支持描述。",
        ctx2,
        ["C反应蛋白连续下降", "降钙素原连续下降", "动态复查提示", "抗感染", "营养支持"],
        ["抗凝"],
        "常规查房最需要突出今日变化和治疗反应，不应重复首程大段病史。",
    ))

    ctx3 = _base_ctx(
        "结肠癌骨髓抑制",
        "女",
        "61岁",
        "结肠癌化疗后乏力1周",
        "患者结肠癌术后化疗后，近1周乏力明显，伴纳差，无明显发热，入院评估骨髓抑制及营养状态。",
        ["结肠恶性肿瘤化疗后", "骨髓抑制", "白细胞减少", "血小板减少", "肿瘤相关贫血"],
        "白细胞1.8×10^9/L↓，中性粒细胞0.7×10^9/L↓，血红蛋白82g/L↓，血小板58×10^9/L↓，白蛋白31g/L↓，CRP8mg/L",
        "重组人粒细胞刺激因子；升血小板胶囊；人血白蛋白10g静脉点滴；生血宝合剂口服",
        formula="黄芪30g 当归12g 党参15g 白术12g 茯苓15g 鸡血藤30g 甘草6g",
        syndrome="气血两虚证",
    )
    scenarios.append(ClinicalScenario(
        "S03",
        "结肠癌化疗后骨髓抑制",
        "验证血常规多系减少、营养支持及中医气血两虚方向。",
        ctx3,
        ["白细胞1.8×10^9/L明显降低", "血小板58×10^9/L明显降低", "骨髓抑制", "血红蛋白82g/L降低", "白蛋白31g/L降低", "营养状态", "中医辨证治疗"],
        ["尿路感染可能"],
        "骨髓抑制场景应提醒医生进一步人工确认白细胞/血小板风险，规则库后续可继续增强分级。",
    ))

    ctx4 = _base_ctx(
        "乳腺癌癌痛",
        "女",
        "56岁",
        "乳腺癌骨转移疼痛加重5天",
        "患者乳腺癌骨转移病史，近5天腰背部疼痛加重，夜间明显，影响睡眠，入院调整镇痛及支持治疗。",
        ["乳腺恶性肿瘤骨转移", "癌痛", "营养不良"],
        "血红蛋白95g/L↓，白蛋白33g/L↓，钙2.62mmol/L↑，ALP180U/L↑，D-二聚体1.8mg/LFEU↑",
        "盐酸羟考酮缓释片10mgbid口服；唑来膦酸；泮托拉唑40mgqd静脉点滴；乳果糖口服液",
        formula="柴胡10g 白芍15g 当归12g 茯苓15g 白术12g 炙甘草6g",
        syndrome="肝郁脾虚证",
    )
    scenarios.append(ClinicalScenario(
        "S04",
        "乳腺癌骨转移癌痛",
        "验证止痛医嘱、护胃、便秘风险和高钙/骨转移相关线索。",
        ctx4,
        ["止痛", "护胃", "血钙2.62mmol/L升高", "D-二聚体1.8mg/LFEU升高"],
        ["抗感染"],
        "癌痛场景里系统只应把已有镇痛医嘱转成病程语言，不自动替医生升级镇痛方案。",
    ))

    ctx5 = _base_ctx(
        "肝癌黄疸",
        "男",
        "66岁",
        "肝癌治疗后皮肤巩膜黄染1周",
        "患者肝恶性肿瘤治疗后，近1周出现皮肤巩膜黄染，伴纳差、尿黄，入院评估肝功能异常原因。",
        ["肝恶性肿瘤", "肝功能异常", "黄疸"],
        "ALT126U/L↑，AST158U/L↑，ALP286U/L↑，GGT332U/L↑，总胆红素96umol/L↑，直接胆红素68umol/L↑，白蛋白29g/L↓，凝血酶原时间16.2s↑",
        "还原型谷胱甘肽；腺苷蛋氨酸；维生素K1 10mg肌注；人血白蛋白10g静脉点滴",
        formula="茵陈20g 栀子10g 大黄6g 茯苓15g 白术12g 甘草6g",
        syndrome="湿热蕴结证",
    )
    scenarios.append(ClinicalScenario(
        "S05",
        "肝癌治疗后黄疸和肝损伤",
        "验证转氨酶、胆汁淤积、胆红素联动及保肝/白蛋白医嘱。",
        ctx5,
        ["总胆红素96umol/L升高", "直接胆红素68umol/L升高", "胆汁淤积", "白蛋白29g/L明显降低"],
        ["尿淀粉酶"],
        "肝损伤场景必须保留鉴别思路：药物、抗肿瘤治疗、胆道梗阻、感染和肿瘤进展。",
    ))

    ctx6 = _base_ctx(
        "胰腺癌腹痛",
        "男",
        "70岁",
        "胰腺癌腹痛、腹胀2天",
        "患者胰腺恶性肿瘤病史，2天来腹痛腹胀加重，伴恶心纳差，入院评估胰腺炎、肠梗阻及肿瘤进展风险。",
        ["胰腺恶性肿瘤", "腹痛待查", "电解质紊乱"],
        "血淀粉酶196U/L↑，脂肪酶612U/L↑，尿淀粉酶1500U/L↑，钾3.1mmol/L↓，钠132mmol/L↓，CRP32mg/L↑",
        "禁食；补液；氯化钾1g静脉点滴；奥美拉唑40mgqd静脉点滴；间苯三酚静脉滴注",
        formula="半夏9g 陈皮6g 茯苓15g 白术12g 厚朴10g 甘草6g",
        syndrome="痰瘀互结证",
    )
    scenarios.append(ClinicalScenario(
        "S06",
        "胰腺癌腹痛合并胰酶升高",
        "验证血尿淀粉酶、脂肪酶联动和低钾低钠治疗语言。",
        ctx6,
        ["尿淀粉酶亦升高", "低钾血症", "血钠132mmol/L降低", "纠正电解质紊乱"],
        ["本次未见尿淀粉酶"],
        "有尿淀粉酶时不能再提示未查尿淀粉酶，这类反向规则很重要。",
    ))

    ctx7 = _base_ctx(
        "胃癌恶液质",
        "女",
        "74岁",
        "胃癌晚期纳差、消瘦2月",
        "患者胃恶性肿瘤晚期，2月来纳差、消瘦，进食量明显下降，入院评估营养支持及症状控制。",
        ["胃恶性肿瘤", "恶液质", "低蛋白血症", "低钠血症"],
        "白蛋白22g/L↓，总蛋白49g/L↓，胆碱酯酶2100U/L↓，钠128mmol/L↓，钾3.4mmol/L↓，血糖3.2mmol/L↓",
        "复方氨基酸250mlqd静脉点滴；中长链脂肪乳250mlqd静脉点滴；人血白蛋白10g静脉点滴；醋酸甲地孕酮口服混悬液",
        formula="黄芪30g 党参15g 白术12g 茯苓15g 山药20g 砂仁6g 甘草6g",
        syndrome="脾胃虚弱证",
    )
    scenarios.append(ClinicalScenario(
        "S07",
        "晚期胃癌恶液质和营养支持",
        "验证严重低蛋白、低钠低钾、营养支持医嘱及不编造治疗。",
        ctx7,
        ["白蛋白22g/L明显降低", "低蛋白血症", "血钠128mmol/L降低", "营养支持"],
        ["抗感染"],
        "对临床医生来说，这类场景输出要能直接变成营养支持和动态复查描述。",
    ))

    ctx8 = _base_ctx(
        "直肠癌趋势",
        "男",
        "64岁",
        "直肠癌术后感染治疗后复查",
        "患者直肠癌术后感染治疗中，今日复查炎症指标较前下降，腹胀较前缓解。",
        ["直肠恶性肿瘤术后", "腹腔感染治疗后", "肿瘤相关贫血"],
        "2026-05-20 CRP98mg/L↑，血红蛋白88g/L↓，白蛋白27g/L↓\n2026-05-22 CRP62mg/L↑，血红蛋白90g/L↓，白蛋白29g/L↓\n2026-05-24 CRP28mg/L↑，血红蛋白94g/L↓，白蛋白31g/L↓",
        "头孢哌酮舒巴坦3gq8h静脉点滴；奥美拉唑40mgqd静脉点滴；复方氨基酸250mlqd静脉点滴",
        syndrome="气阴两虚证",
    )
    ctx8.daily_status.new_labs = ctx8.labs_raw
    scenarios.append(ClinicalScenario(
        "S08",
        "直肠癌术后感染治疗趋势复查",
        "验证多日期趋势：CRP 下降、白蛋白/血红蛋白改善但仍需观察。",
        ctx8,
        ["C反应蛋白连续下降", "血红蛋白连续升高", "白蛋白连续升高", "抗感染"],
        ["本次未见尿淀粉酶"],
        "常规查房的价值在这里：突出较前变化，而不是重写入院病史。",
    ))

    ctx9 = _base_ctx(
        "",
        "",
        "",
        "",
        "患者外院提示恶性肿瘤治疗后不适，资料不全，入院后需进一步补充病史。",
        [],
        "血红蛋白92g/L↓，白蛋白30g/L↓",
        "氯化钠注射液；复方氨基酸注射液",
    )
    ctx9.tcm_observation.tongue = ""
    ctx9.tcm_observation.pulse = ""
    ctx9.treatment.tcm_formula_raw = ""
    scenarios.append(ClinicalScenario(
        "S09",
        "资料极少的入院初稿",
        "验证基本资料全空时不阻断生成，缺项进入质控，不胡编。",
        ctx9,
        ["未详", "待补充", "质控"],
        ["张三", "JSON"],
        "临床真实场景里经常先拿到碎片资料，系统应先给可编辑初稿和缺项提醒。",
    ))

    ctx10 = _base_ctx(
        "混合粘贴患者",
        "男",
        "69岁",
        "恶性肿瘤治疗后乏力、腹胀",
        "患者复制资料格式混杂，含医嘱、检验和中药处方，医生希望直接粘贴后生成病程语言。",
        ["恶性肿瘤治疗后", "腹胀", "低蛋白血症"],
        "2026-03-06凝血仪SYNTH100:＃凝血酶原时间12.5s↑，＃纤维蛋白原3.95g/L↑，D-二聚体4.67mg/LFEU↑；2026-03-06生化仪:＃白蛋白24.2g/L1，＃血淀粉酶145.0UL↑，＃脂肪酶417UL↑，＃尿素12.15mmoL↑，＃肌酐55.7umol/L；",
        "人血白蛋白10gmd静脉点滴；注射用头孢他啶1.5gq12h静脉点滴；盐酸氨溴索30mgq12h静推；氯化钾0.75gqd静脉点滴",
    )
    scenarios.append(ClinicalScenario(
        "S10",
        "OCR 混合检验和医嘱大段粘贴",
        "验证原始粘贴容错、凝血纤溶、低蛋白、胰酶、抗感染和电解质治疗。",
        ctx10,
        ["白蛋白24.2g/L明显降低", "D-二聚体4.67mg/LFEU升高", "血淀粉酶145U/L升高", "抗感染", "纠正电解质紊乱"],
        ["自动下医嘱", "JSON"],
        "这类输入最接近病区实际复制内容，目标是能解析多少用多少，不能确定的保留人工审核。",
    ))

    return scenarios


def run_clinical_batch(output_dir: str = "") -> Dict:
    started = time.time()
    output_dir = output_dir or os.path.join(tempfile.gettempdir(), "MedicalRecordAssistantClinicalBatch")
    os.makedirs(output_dir, exist_ok=True)

    renderer = RecordRenderer()
    qc = QCChecker()
    lab_engine = LabEngine()
    order_engine = OrderEngine()
    formula_engine = FormulaEngine()
    scenario_results = []
    markdown_sections = [
        "# 病历辅助系统临床 10 场景离线验收报告",
        "",
        "本报告由本地规则引擎生成，运行时禁用网络 socket，用于模拟临床医生粘贴病史、检验、医嘱和中药处方后的实际输出表现。",
        "",
    ]

    with _network_disabled():
        for scenario in build_clinical_scenarios():
            lab = lab_engine.analyze(scenario.ctx.daily_status.new_labs or scenario.ctx.labs_raw)
            order = order_engine.analyze(scenario.ctx.orders_raw)
            formula = formula_engine.analyze(
                scenario.ctx.treatment.tcm_formula_raw,
                syndrome=scenario.ctx.diagnosis.tcm_syndrome,
            )
            docs: Dict[str, str] = {}
            qc_counts: Dict[str, int] = {}
            qc_text = []
            related_docs: Dict[str, str] = {}
            for kind in DOC_KINDS:
                docs[kind] = renderer.render(kind, scenario.ctx)
                reminders = qc.check(kind, docs[kind], scenario.ctx, related_docs)
                qc_counts[kind] = len(reminders)
                if reminders:
                    qc_text.extend(["{0}: {1}".format(DOC_LABELS[kind], item) for item in reminders])
                related_docs[kind] = docs[kind]

            combined = "\n".join([
                lab.abnormal_summary,
                lab.trend_summary,
                lab.system_summary,
                order.treatment_summary,
                formula.concise_explanation,
                "\n".join(docs.values()),
                "质控 " + "；".join(qc_text),
            ])
            expected = {token: token in combined for token in scenario.expected_tokens}
            forbidden = {token: token not in combined for token in scenario.forbidden_tokens}
            checks = {
                "expected_tokens": all(expected.values()),
                "forbidden_tokens": all(forbidden.values()),
                "five_documents": all(len(docs[k]) > 120 for k in DOC_KINDS),
                "first_course_complete": all(label in docs["first_course"] for label in ["病例特点", "中医辨病辨证依据", "西医诊断依据", "鉴别诊断", "诊疗计划"]),
                "chief_layer": "主任医师" in docs["first_chief_round"] and "预后" in docs["first_chief_round"] and "下级医师" in docs["first_chief_round"],
                "routine_daily_focus": "今日主治医师查房" in docs["routine_attending_round"] and "今日" in docs["routine_attending_round"],
                "editable_plain_text": "{" not in combined and "}" not in combined and "JSON" not in combined,
            }
            passed = all(checks.values())

            scenario_doc = "\n\n".join([
                "## {0} {1}".format(scenario.scenario_id, scenario.title),
                "### 检验分析",
                lab.abnormal_summary,
                lab.trend_summary or "无多日期趋势。",
                "### 医嘱语言",
                order.treatment_summary,
                "### 中药方解",
                formula.concise_explanation or "未提供中药处方。",
                "### 五类文书节选",
                "\n\n".join("【{0}】\n{1}".format(DOC_LABELS[k], docs[k][:800]) for k in DOC_KINDS),
                "### 质控提醒",
                "\n".join(qc_text) if qc_text else "未发现明显缺项。",
            ])
            scenario_path = os.path.join(output_dir, "{0}_{1}.txt".format(scenario.scenario_id, scenario.title.replace("/", "_")))
            export_text_to_txt(scenario_path, scenario_doc)

            markdown_sections.extend([
                "## {0} {1}".format(scenario.scenario_id, scenario.title),
                "",
                "- 临床焦点：{0}".format(scenario.focus),
                "- 使用判断：{0}".format(scenario.usability_note),
                "- 结论：{0}".format("通过" if passed else "需复核"),
                "- 检验摘要：{0}".format(_preview(lab.abnormal_summary, 360)),
                "- 趋势摘要：{0}".format(lab.trend_summary or "无多日期趋势。"),
                "- 医嘱摘要：{0}".format(order.treatment_summary),
                "- 方解摘要：{0}".format(formula.concise_explanation or "未提供中药处方。"),
                "- 质控数量：{0}".format(sum(qc_counts.values())),
                "",
            ])
            scenario_results.append({
                "scenario_id": scenario.scenario_id,
                "title": scenario.title,
                "focus": scenario.focus,
                "passed": passed,
                "checks": checks,
                "expected_tokens": expected,
                "forbidden_tokens": forbidden,
                "lab_abnormal_count": len(lab.abnormal_items),
                "lab_summary": lab.abnormal_summary,
                "lab_trend_summary": lab.trend_summary,
                "order_summary": order.treatment_summary,
                "formula_summary": formula.concise_explanation,
                "document_lengths": {k: len(v) for k, v in docs.items()},
                "qc_counts": qc_counts,
                "scenario_output": scenario_path,
            })

    report_md = "\n".join(markdown_sections).strip() + "\n"
    md_path = os.path.join(output_dir, "clinical_batch_report.md")
    txt_path = os.path.join(output_dir, "clinical_batch_report.txt")
    docx_path = os.path.join(output_dir, "clinical_batch_report.docx")
    json_path = os.path.join(output_dir, "clinical_batch_report.json")
    export_text_to_txt(md_path, report_md)
    export_text_to_txt(txt_path, report_md)
    export_text_to_docx(docx_path, report_md, title="病历辅助系统临床 10 场景离线验收报告")

    result = {
        "success": all(item["passed"] for item in scenario_results),
        "elapsed_seconds": round(time.time() - started, 3),
        "scenario_count": len(scenario_results),
        "output_dir": output_dir,
        "markdown_path": md_path,
        "txt_path": txt_path,
        "docx_path": docx_path,
        "json_path": json_path,
        "scenarios": scenario_results,
    }
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    return result


def _preview(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "……"
