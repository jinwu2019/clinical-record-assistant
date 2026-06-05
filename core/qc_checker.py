"""Quality-control reminders. QC never blocks generated text."""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from core.patient_context import PatientContext


class QCChecker:
    def check(self, kind: str, text: str, ctx: PatientContext, related_docs: Optional[Dict[str, str]] = None) -> List[str]:
        related_docs = related_docs or {}
        if kind == "admission_history":
            return self._admission(ctx)
        if kind == "first_course":
            return self._first_course(text, ctx)
        if kind == "first_attending_round":
            return self._attending(text, related_docs.get("first_course", ""))
        if kind == "first_chief_round":
            return self._chief(text, related_docs.get("first_attending_round", ""))
        if kind == "routine_attending_round":
            return self._routine(text, ctx, related_docs.get("first_course", ""))
        return []

    def format(self, reminders: List[str]) -> str:
        if not reminders:
            return "【质控提醒】\n未发现明显缺项，请医生结合原始资料进一步审核。"
        return "【质控提醒】\n" + "\n".join("{0}. {1}".format(i + 1, r) for i, r in enumerate(reminders))

    def _admission(self, ctx: PatientContext) -> List[str]:
        r = []
        if not ctx.history.chief_complaint.strip():
            r.append("入院病史缺少主诉。")
        if not ctx.history.present_illness.strip():
            r.append("入院病史缺少现病史。")
        elif not re.search(r"\d{4}|年|月|日|天|周|月前|年前", ctx.history.present_illness):
            r.append("现病史可能缺少明确时间线。")
        aux = ctx.exam.auxiliary_exam_raw or ctx.history.raw_text
        if aux and not re.search(r"\d{4}|年|月|日", aux):
            r.append("辅助检查可能缺少检查日期。")
        if aux and not re.search(r"医院|院|中心|门诊|外院", aux):
            r.append("辅助检查可能缺少医院或地点。")
        if not aux.strip():
            r.append("辅助检查内容待补充。")
        if not ctx.tcm_observation.tongue.strip():
            r.append("中医四诊缺少舌象。")
        if not ctx.tcm_observation.pulse.strip():
            r.append("中医四诊缺少脉象。")
        if not ctx.diagnosis.western_diagnoses and not ctx.diagnosis.tcm_diagnosis:
            r.append("中西医诊断均为空。")
        return r

    def _first_course(self, text: str, ctx: PatientContext) -> List[str]:
        r = []
        for label in ["病例特点", "中医辨病辨证依据", "西医诊断依据", "中医鉴别诊断", "西医鉴别诊断", "诊疗计划"]:
            if label not in text:
                r.append("首次病程缺少{0}。".format(label))
        if ctx.diagnosis.tcm_syndrome and (not ctx.tcm_observation.tongue or not ctx.tcm_observation.pulse):
            r.append("当前中医辨证有证型，但缺少舌脉依据。")
        if "中医" not in _section_after(text, "诊疗计划"):
            r.append("诊疗计划可能缺少中医治疗。")
        if "西医" not in _section_after(text, "诊疗计划") and "治疗上" not in text:
            r.append("诊疗计划可能缺少西医治疗。")
        if ctx.diagnosis.western_diagnoses and text.count("：依据") + text.count("：") < len(ctx.diagnosis.western_diagnoses):
            r.append("西医诊断依据可能未逐条对应诊断。")
        return r

    def _attending(self, text: str, first_course: str) -> List[str]:
        r = []
        if "主治医师查房" not in text:
            r.append("首次主治查房未体现“主治医师查房”。")
        if not any(s in text for s in ["主治医师认为", "主治医师指出", "查房意见"]):
            r.append("首次主治查房缺少主治医师意见。")
        if not any(s in text for s in ["诊断", "考虑"]):
            r.append("首次主治查房缺少诊断确认或补充。")
        if "治疗" not in text:
            r.append("首次主治查房缺少治疗指导。")
        if not any(s in text for s in ["注意", "观察", "风险"]):
            r.append("首次主治查房缺少注意事项。")
        if first_course and similarity(text, first_course) > 0.72:
            r.append("首次主治查房与首次病程过于相似，可能存在大段复制。")
        return r

    def _chief(self, text: str, attending: str) -> List[str]:
        r = []
        if "主任医师查房" not in text:
            r.append("首次主任查房未体现“主任医师查房”。")
        for key, msg in [
            ("病情分析", "缺少主任层级病情分析。"),
            ("主要矛盾", "缺少当前主要矛盾。"),
            ("中西医结合", "缺少中西医结合治疗思路。"),
            ("下级医师", "缺少对下级医师诊疗方案的指导。"),
            ("风险", "缺少风险提示。"),
            ("预后", "缺少预后判断。"),
        ]:
            if key not in text:
                r.append(msg)
        if attending and similarity(text, attending) > 0.70:
            r.append("首次主任查房与主治查房过于相似，需体现主任层级分析。")
        return r

    def _routine(self, text: str, ctx: PatientContext, first_course: str) -> List[str]:
        r = []
        if not ctx.daily_status.symptoms_today.strip():
            r.append("常规查房缺少今日症状变化。")
        if not (ctx.daily_status.vital_signs.strip() or ctx.daily_status.physical_exam_today.strip()):
            r.append("常规查房缺少生命体征或查体。")
        if not (ctx.daily_status.new_labs.strip() or ctx.labs_raw.strip()):
            r.append("常规查房缺少新检查或新化验结果。")
        if "主治医师" not in text:
            r.append("常规查房缺少主治医师意见。")
        if not any(s in text for s in ["治疗上", "继续", "调整"]):
            r.append("常规查房缺少治疗调整或继续治疗说明。")
        if ("血钾降低" in text or "低钾" in text) and not any(s in text for s in ["补钾", "电解质", "复查"]):
            r.append("当前引用血钾降低，但未写纠正电解质或复查计划。")
        if first_course and similarity(text, first_course) > 0.65:
            r.append("常规查房与首次病程过于相似，应突出今日变化、新结果和治疗调整。")
        return r


def _section_after(text: str, label: str) -> str:
    if label not in text:
        return ""
    return text.split(label, 1)[1]


def similarity(a: str, b: str) -> float:
    sa = set(re.sub(r"\s+", "", a or ""))
    sb = set(re.sub(r"\s+", "", b or ""))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / float(len(sa | sb))

