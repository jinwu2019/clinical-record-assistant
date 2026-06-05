"""Rule-based diagnostic evidence and TCM reasoning helpers."""
from __future__ import annotations

from typing import List

from core.patient_context import PatientContext
from core.rule_loader import load_rule_file


class DiagnosisEngine:
    def __init__(self):
        self.diagnosis_rules = load_rule_file("diagnosis_rules.json")
        self.tcm_rules = load_rule_file("tcm_syndrome_rules.json")

    def western_evidence(self, ctx: PatientContext, lab_summary: str = "") -> List[str]:
        diagnoses = ctx.diagnosis.western_diagnoses or []
        if not diagnoses:
            return ["西医诊断待补充，需结合病史、查体及辅助检查进一步明确。"]
        out = []
        for idx, diagnosis in enumerate(diagnoses, 1):
            out.append("{0}. {1}：{2}".format(idx, diagnosis, self._evidence_for(diagnosis, ctx, lab_summary)))
        return out

    def tcm_reasoning(self, ctx: PatientContext) -> str:
        syndrome = ctx.diagnosis.tcm_syndrome or "证型待补充"
        rule = self._syndrome_rule(syndrome)
        symptoms = _compact([
            ctx.history.chief_complaint,
            ctx.daily_status.symptoms_today,
            ctx.tcm_observation.appetite,
            ctx.tcm_observation.sleep,
            ctx.tcm_observation.stool,
        ]) or "症状资料待补充"
        tongue = "舌{0}".format(ctx.tcm_observation.tongue) if ctx.tcm_observation.tongue else "舌象待补充"
        pulse = "脉{0}".format(ctx.tcm_observation.pulse) if ctx.tcm_observation.pulse else "脉象待补充"
        mechanism = rule.get("mechanism", "病机需结合四诊资料进一步辨析")
        treatment = rule.get("treatment", "治法待补充")
        return (
            "患者以{symptoms}为主要表现，结合{tongue}、{pulse}，考虑病位、病性及病机为{mechanism}，"
            "辨证属{syndrome}，治以{treatment}。"
        ).format(symptoms=symptoms, tongue=tongue, pulse=pulse, mechanism=mechanism, syndrome=syndrome, treatment=treatment)

    def treatment_for_syndrome(self, syndrome: str) -> str:
        return self._syndrome_rule(syndrome).get("treatment", "")

    def _evidence_for(self, diagnosis: str, ctx: PatientContext, lab_summary: str) -> str:
        rule = self._diagnosis_rule(diagnosis)
        if rule:
            return rule.get("evidence_template", "依据已提供病史及相关检查，目前诊断考虑成立。")
        if "贫血" in diagnosis and "血红蛋白" in lab_summary:
            return "依据血红蛋白下降，结合患者肿瘤病史及临床表现，目前考虑。"
        if "低蛋白" in diagnosis and "白蛋白" in lab_summary:
            return "依据白蛋白降低，提示营养状态欠佳，目前诊断考虑。"
        if "低钾" in diagnosis and "血钾" in lab_summary:
            return "依据血钾降低，目前诊断考虑。"
        if "感染" in diagnosis and ("炎症" in lab_summary or "C反应蛋白" in lab_summary):
            return "依据炎症指标升高，需结合症状、体征及病原学检查综合判断。"
        return "依据患者病史、查体及已提供辅助检查，目前诊断考虑，仍需结合原始资料人工确认。"

    def _diagnosis_rule(self, diagnosis: str):
        for item in self.diagnosis_rules.get("diagnoses", []):
            names = [item.get("name", "")] + item.get("aliases", [])
            if any(n and n in diagnosis for n in names):
                return item
        return None

    def _syndrome_rule(self, syndrome: str):
        for item in self.tcm_rules.get("syndromes", []):
            if item.get("name") == syndrome:
                return item
        return {}


def _compact(parts: List[str]) -> str:
    vals = []
    for p in parts:
        p = (p or "").strip()
        if p and p not in vals:
            vals.append(p)
    return "、".join(vals[:5])

