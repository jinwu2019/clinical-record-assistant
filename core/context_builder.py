"""Build and enrich PatientContext from free pasted text."""
from __future__ import annotations

import re
from typing import Dict, List

from core.patient_context import PatientContext, split_diagnoses


SECTION_ALIASES: Dict[str, List[str]] = {
    "chief_complaint": ["主诉"],
    "present_illness": ["现病史", "病史"],
    "past_history": ["既往史"],
    "personal_history": ["个人史"],
    "marriage_history": ["婚育史", "月经史"],
    "family_history": ["家族史"],
    "allergy_history": ["过敏史"],
    "operation_history": ["手术史"],
    "transfusion_history": ["输血史"],
    "infectious_history": ["传染病史"],
    "physical_exam": ["体格检查", "查体"],
    "special_exam": ["专科检查"],
    "auxiliary_exam_raw": ["辅助检查", "外院检查"],
    "western_diagnoses": ["西医诊断", "入院诊断"],
    "tcm_diagnosis": ["中医诊断"],
    "tcm_syndrome": ["中医证型", "证型"],
}


class ContextBuilder:
    def enrich_from_history_text(self, ctx: PatientContext) -> PatientContext:
        text = ctx.history.raw_text or ""
        if not text:
            return ctx
        sections = extract_sections(text)
        for field, aliases in SECTION_ALIASES.items():
            value = first_section(sections, aliases)
            if not value:
                continue
            if field in ("physical_exam", "special_exam", "auxiliary_exam_raw"):
                if not getattr(ctx.exam, field):
                    setattr(ctx.exam, field, value)
            elif field == "western_diagnoses":
                if not ctx.diagnosis.western_diagnoses:
                    ctx.diagnosis.western_diagnoses = split_diagnoses(value)
            elif field in ("tcm_diagnosis", "tcm_syndrome"):
                if not getattr(ctx.diagnosis, field):
                    setattr(ctx.diagnosis, field, value.strip())
            elif hasattr(ctx.history, field) and not getattr(ctx.history, field):
                setattr(ctx.history, field, value)
        self._extract_tongue_pulse(ctx, text)
        return ctx

    def _extract_tongue_pulse(self, ctx: PatientContext, text: str) -> None:
        if not ctx.tcm_observation.tongue:
            m = re.search(r"舌(?:质)?([^，。；;\n]{1,12})", text)
            if m:
                ctx.tcm_observation.tongue = m.group(1).strip()
        if not ctx.tcm_observation.coating:
            m = re.search(r"苔([^，。；;\n]{1,12})", text)
            if m:
                ctx.tcm_observation.coating = m.group(1).strip()
        if not ctx.tcm_observation.pulse:
            m = re.search(r"脉([^，。；;\n]{1,12})", text)
            if m:
                ctx.tcm_observation.pulse = m.group(1).strip()


def extract_sections(text: str) -> Dict[str, str]:
    sections: Dict[str, str] = {}
    current = ""
    buf: List[str] = []
    headings = []
    for names in SECTION_ALIASES.values():
        headings.extend(names)
    heading_re = re.compile(r"^\s*({0})\s*[:：]?\s*(.*)$".format("|".join(map(re.escape, headings))))
    for line in (text or "").splitlines():
        m = heading_re.match(line.strip())
        if m:
            if current:
                sections[current] = "\n".join(buf).strip()
            current = m.group(1)
            buf = [m.group(2).strip()] if m.group(2).strip() else []
        else:
            if current:
                buf.append(line)
    if current:
        sections[current] = "\n".join(buf).strip()
    return sections


def first_section(sections: Dict[str, str], aliases: List[str]) -> str:
    for a in aliases:
        if sections.get(a):
            return sections[a]
    return ""

