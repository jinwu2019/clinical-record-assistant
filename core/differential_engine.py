"""Differential diagnosis text from local rules."""
from __future__ import annotations

from typing import List

from core.patient_context import PatientContext
from core.rule_loader import load_rule_file


class DifferentialEngine:
    def __init__(self):
        self.rules = load_rule_file("differential_rules.json")

    def western(self, ctx: PatientContext) -> List[str]:
        text = " ".join([
            ctx.history.chief_complaint,
            ctx.history.present_illness,
            ctx.daily_status.symptoms_today,
            ctx.exam.physical_exam,
        ])
        out = []
        for item in self.rules.get("western", []):
            if any(kw in text for kw in item.get("keywords", [])):
                out.append(item.get("text", "需结合临床进一步鉴别。"))
        if not out:
            out.append("结合患者症状、体征及辅助检查，需与肿瘤进展、感染、治疗相关不良反应及基础疾病变化等相鉴别。")
        return out[:4]

    def tcm(self, ctx: PatientContext) -> List[str]:
        syndrome = ctx.diagnosis.tcm_syndrome
        for item in self.rules.get("tcm", []):
            if item.get("syndrome") == syndrome:
                return item.get("texts", [])[:3]
        return ["中医方面需结合症状、舌脉及病程演变，与气血阴阳亏虚、气滞血瘀、痰湿湿热等证候相鉴别。"]

