"""Reusable wrapper around the existing TCM prescription analyzer."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Tuple

from core.rule_loader import load_rule_file
from core.tcm_analyzer import TCMAnalyzer
from utils.tcm_normalizer import parse_prescription


@dataclass
class FormulaAnalysis:
    herbs: List[Tuple[str, str, str]] = field(default_factory=list)
    concise_explanation: str = ""
    detailed_explanation: str = ""
    unknowns: List[str] = field(default_factory=list)


class FormulaEngine:
    def __init__(self):
        self.analyzer = TCMAnalyzer()
        self.rules = load_rule_file("tcm_syndrome_rules.json")

    def analyze(self, prescription_text: str, syndrome: str = "", treatment: str = "") -> FormulaAnalysis:
        herbs = [
            (name, _dose_text(dose), unit)
            for name, dose, unit in parse_prescription(prescription_text or "")
        ]
        names = [h[0] for h in herbs]
        concise = self._course_explanation(names, syndrome=syndrome, treatment=treatment)
        try:
            detailed = self.analyzer.analyze(prescription_text or "")
        except Exception:
            detailed = concise
        unknowns = []
        if "未能识别功效：" in detailed:
            unknowns = detailed.split("未能识别功效：", 1)[1].strip("。").split("、")
        return FormulaAnalysis(
            herbs=herbs,
            concise_explanation=concise,
            detailed_explanation=detailed,
            unknowns=[u for u in unknowns if u],
        )

    def _course_explanation(self, names: List[str], syndrome: str, treatment: str) -> str:
        if not names:
            return "中药处方暂未提供，需结合中医辨证后完善。"
        treatment = treatment or self._treatment_for_syndrome(syndrome) or self._infer_treatment(names)
        segments = []
        if any(n in names for n in ("黄芪", "党参", "太子参", "人参")):
            hs = [n for n in ("黄芪", "党参", "太子参", "人参") if n in names]
            segments.append("{0}补益脾肺之气".format("、".join(hs)))
        if any(n in names for n in ("白术", "茯苓")):
            hs = [n for n in ("白术", "茯苓") if n in names]
            segments.append("{0}健脾渗湿".format("、".join(hs)))
        if any(n in names for n in ("陈皮", "半夏")):
            hs = [n for n in ("陈皮", "半夏") if n in names]
            segments.append("{0}理气化痰和胃".format("、".join(hs)))
        if "甘草" in names:
            segments.append("甘草调和诸药")
        if not segments:
            return "中药以{0}为法，方药组成及剂量均以原处方为准，方义需结合具体证候人工确认。".format(treatment)
        return "中药以{0}为法。方中{1}。".format(treatment, "，".join(segments))

    def _treatment_for_syndrome(self, syndrome: str) -> str:
        for item in self.rules.get("syndromes", []):
            if item.get("name") == syndrome:
                return item.get("treatment", "")
        return ""

    def _infer_treatment(self, names: List[str]) -> str:
        if any(n in names for n in ("黄芪", "党参", "白术", "茯苓")):
            if any(n in names for n in ("陈皮", "半夏")):
                return "益气健脾、理气和中"
            return "益气健脾"
        return "辨证施治"


def _dose_text(dose) -> str:
    try:
        val = float(dose)
        if val.is_integer():
            return str(int(val))
        return str(val)
    except Exception:
        return str(dose or "")
