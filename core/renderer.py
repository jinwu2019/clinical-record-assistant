"""Jinja2 record renderer."""
from __future__ import annotations

from typing import Dict, List

from jinja2 import Environment, FileSystemLoader, select_autoescape

from core.context_builder import ContextBuilder
from core.diagnosis_engine import DiagnosisEngine
from core.differential_engine import DifferentialEngine
from core.formula_engine import FormulaEngine
from core.lab_engine import LabEngine
from core.order_engine import OrderEngine
from core.patient_context import PatientContext
from core.rule_loader import get_templates_dir


DOC_TEMPLATES = {
    "admission_history": "admission_history.md.j2",
    "first_course": "first_course.md.j2",
    "first_attending_round": "first_attending_round.md.j2",
    "first_chief_round": "first_chief_round.md.j2",
    "routine_attending_round": "routine_attending_round.md.j2",
}


DOC_TITLES = {
    "admission_history": "入院病史",
    "first_course": "首次住院病程记录",
    "first_attending_round": "首次主治医师查房记录",
    "first_chief_round": "首次主任医师查房记录",
    "routine_attending_round": "常规主治医师查房记录",
}


class RecordRenderer:
    def __init__(self):
        self.env = Environment(
            loader=FileSystemLoader(get_templates_dir()),
            autoescape=select_autoescape(enabled_extensions=()),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.builder = ContextBuilder()
        self.lab_engine = LabEngine()
        self.order_engine = OrderEngine()
        self.formula_engine = FormulaEngine()
        self.diagnosis_engine = DiagnosisEngine()
        self.diff_engine = DifferentialEngine()

    def render(self, kind: str, ctx: PatientContext) -> str:
        if kind not in DOC_TEMPLATES:
            raise ValueError("Unknown document kind: {0}".format(kind))
        ctx = self.builder.enrich_from_history_text(ctx)
        ctx.ensure_dates()
        data = self._build_data(ctx)
        return self.env.get_template(DOC_TEMPLATES[kind]).render(**data).strip() + "\n"

    def _build_data(self, ctx: PatientContext) -> Dict:
        lab = self.lab_engine.analyze((ctx.daily_status.new_labs or ctx.labs_raw) if ctx.daily_status.new_labs else ctx.labs_raw)
        order = self.order_engine.analyze(ctx.orders_raw)
        treatment = self.diagnosis_engine.treatment_for_syndrome(ctx.diagnosis.tcm_syndrome)
        formula = self.formula_engine.analyze(
            ctx.treatment.tcm_formula_raw,
            syndrome=ctx.diagnosis.tcm_syndrome,
            treatment=treatment,
        )
        formula_text = formula.concise_explanation
        ctx.treatment.formula_explanation = formula_text
        western_evidence = self.diagnosis_engine.western_evidence(ctx, lab.abnormal_summary)
        treatment_plan = self._treatment_plan(ctx, order.treatment_summary, formula_text)
        return {
            "ctx": ctx,
            "blank": blank,
            "basic_line": basic_line(ctx),
            "diagnoses_text": diagnoses_text(ctx),
            "tcm_observation_text": tcm_observation_text(ctx),
            "case_features": case_features(ctx, lab.abnormal_summary),
            "tcm_reasoning": self.diagnosis_engine.tcm_reasoning(ctx),
            "western_evidence": western_evidence,
            "western_differentials": self.diff_engine.western(ctx),
            "tcm_differentials": self.diff_engine.tcm(ctx),
            "treatment_plan": treatment_plan,
            "lab_summary": lab.abnormal_summary,
            "lab_system_summary": lab.system_summary,
            "lab_trend_summary": lab.trend_summary,
            "order_summary": order.treatment_summary,
            "formula_text": formula_text,
            "record_date": ctx.patient_basic.record_date or blank("日期"),
        }

    def _treatment_plan(self, ctx: PatientContext, order_summary: str, formula_text: str) -> List[str]:
        return [
            "一般治疗：根据病情予以相应护理、饮食指导及基础支持治疗。",
            "完善相关检查：结合病情完善血常规、生化、凝血、肿瘤标志物、影像学及必要的病原学检查。",
            "西医治疗：{0}".format(order_summary),
            "中医辨证治疗：{0}".format(formula_text),
            "中医适宜技术：{0}".format(ctx.treatment.external_tcm_therapy or "可结合病情选择穴位贴敷、艾灸、耳穴等，具体由医生审核。"),
            "营养支持：评估营养状态，必要时予营养支持及白蛋白等指标动态复查。",
            "对症处理：针对疼痛、恶心呕吐、腹胀、便秘、电解质紊乱等予相应处理。",
            "病情观察：密切观察症状、体征、出入量及检验指标变化。",
            "医患沟通：向患者及家属交代病情、检查治疗计划及可能风险。",
        ]


def blank(label: str = "") -> str:
    return "待补充" if label else "待补充"


def basic_line(ctx: PatientContext) -> str:
    b = ctx.patient_basic
    items = [
        ("姓名", b.name or "未详"),
        ("性别", b.gender or "未详"),
        ("年龄", b.age or "未详"),
        ("床号", b.bed_no or "未详"),
        ("住院号", b.hospital_no or "未详"),
        ("入院日期", b.admission_date or "未详"),
    ]
    return "，".join("{0}：{1}".format(k, v) for k, v in items)


def diagnoses_text(ctx: PatientContext) -> str:
    western = "；".join(ctx.diagnosis.western_diagnoses) if ctx.diagnosis.western_diagnoses else "待补充"
    tcm = ctx.diagnosis.tcm_diagnosis or "待补充"
    syndrome = ctx.diagnosis.tcm_syndrome or "待补充"
    return "中医诊断：{0}；证型：{1}；西医诊断：{2}".format(tcm, syndrome, western)


def tcm_observation_text(ctx: PatientContext) -> str:
    t = ctx.tcm_observation
    parts = []
    for label, val in [
        ("神志", t.spirit), ("面色", t.complexion), ("纳食", t.appetite),
        ("睡眠", t.sleep), ("小便", t.urine), ("大便", t.stool),
        ("舌象", t.tongue), ("苔象", t.coating), ("脉象", t.pulse),
    ]:
        if val:
            parts.append("{0}{1}".format(label, val))
    return "，".join(parts) if parts else (t.raw_text or "四诊资料待补充")


def case_features(ctx: PatientContext, lab_summary: str) -> List[str]:
    h = ctx.history
    e = ctx.exam
    diagnoses = "、".join(ctx.diagnosis.western_diagnoses[:3]) or ctx.diagnosis.tcm_diagnosis or "诊断待补充"
    return [
        "患者{0}，因“{1}”入院。".format(basic_line(ctx), h.chief_complaint or "主诉待补充"),
        "现病史核心过程：{0}".format(shorten(h.present_illness or h.raw_text or "待补充")),
        "目前主要症状：{0}".format(ctx.daily_status.symptoms_today or h.chief_complaint or "待补充"),
        "体格检查/专科检查：{0}".format(shorten((e.physical_exam or "") + " " + (e.special_exam or "") or "待补充")),
        "辅助检查：{0}".format(lab_summary or e.auxiliary_exam_raw or "待补充"),
        "初步诊断方向：{0}。".format(diagnoses),
    ]


def shorten(text: str, limit: int = 180) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "……"

