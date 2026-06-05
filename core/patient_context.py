"""
PatientContext: unified local state for record generation.

The app is intentionally rule/template driven. These dataclasses keep raw
clinical text together with the fields that can be parsed confidently; missing
values stay blank and are handled by renderers/QC as "待补充" instead of being
invented.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


@dataclass
class PatientBasic:
    name: str = ""
    gender: str = ""
    age: str = ""
    bed_no: str = ""
    hospital_no: str = ""
    admission_date: str = ""
    record_date: str = ""
    attending_doctor: str = ""
    chief_doctor: str = ""


@dataclass
class HistoryInfo:
    chief_complaint: str = ""
    present_illness: str = ""
    past_history: str = ""
    personal_history: str = ""
    marriage_history: str = ""
    family_history: str = ""
    allergy_history: str = ""
    operation_history: str = ""
    transfusion_history: str = ""
    infectious_history: str = ""
    raw_text: str = ""


@dataclass
class TCMObservation:
    spirit: str = ""
    complexion: str = ""
    appetite: str = ""
    sleep: str = ""
    urine: str = ""
    stool: str = ""
    tongue: str = ""
    coating: str = ""
    pulse: str = ""
    raw_text: str = ""


@dataclass
class ExamInfo:
    physical_exam: str = ""
    special_exam: str = ""
    auxiliary_exam_raw: str = ""
    external_exam: str = ""


@dataclass
class DiagnosisInfo:
    western_diagnoses: List[str] = field(default_factory=list)
    tcm_diagnosis: str = ""
    tcm_syndrome: str = ""


@dataclass
class TreatmentInfo:
    western_treatment: str = ""
    tcm_formula_raw: str = ""
    formula_explanation: str = ""
    external_tcm_therapy: str = ""


@dataclass
class DailyStatus:
    symptoms_today: str = ""
    vital_signs: str = ""
    intake_output: str = ""
    new_labs: str = ""
    new_imaging: str = ""
    culture_results: str = ""
    treatment_response: str = ""
    doctor_opinion: str = ""
    physical_exam_today: str = ""


@dataclass
class PatientContext:
    patient_basic: PatientBasic = field(default_factory=PatientBasic)
    history: HistoryInfo = field(default_factory=HistoryInfo)
    tcm_observation: TCMObservation = field(default_factory=TCMObservation)
    exam: ExamInfo = field(default_factory=ExamInfo)
    labs_raw: str = ""
    orders_raw: str = ""
    diagnosis: DiagnosisInfo = field(default_factory=DiagnosisInfo)
    treatment: TreatmentInfo = field(default_factory=TreatmentInfo)
    daily_status: DailyStatus = field(default_factory=DailyStatus)

    def ensure_dates(self) -> None:
        if not self.patient_basic.record_date:
            self.patient_basic.record_date = _today()

    def to_dict(self) -> Dict[str, Any]:
        self.ensure_dates()
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PatientContext":
        data = data or {}
        ctx = cls()
        ctx.patient_basic = PatientBasic(**_filter(PatientBasic, data.get("patient_basic", {})))
        ctx.history = HistoryInfo(**_filter(HistoryInfo, data.get("history", {})))
        ctx.tcm_observation = TCMObservation(**_filter(TCMObservation, data.get("tcm_observation", {})))
        ctx.exam = ExamInfo(**_filter(ExamInfo, data.get("exam", {})))
        ctx.labs_raw = data.get("labs_raw", "") or data.get("labs", {}).get("raw_text", "")
        ctx.orders_raw = data.get("orders_raw", "") or data.get("orders", {}).get("raw_text", "")
        ctx.diagnosis = DiagnosisInfo(**_filter(DiagnosisInfo, data.get("diagnosis", {})))
        ctx.treatment = TreatmentInfo(**_filter(TreatmentInfo, data.get("treatment", {})))
        ctx.daily_status = DailyStatus(**_filter(DailyStatus, data.get("daily_status", {})))
        ctx.ensure_dates()
        return ctx


def _filter(cls, data: Dict[str, Any]) -> Dict[str, Any]:
    data = data or {}
    allowed = set(cls.__dataclass_fields__.keys())
    return {k: v for k, v in data.items() if k in allowed}


def split_diagnoses(text: str) -> List[str]:
    if not text:
        return []
    parts = []
    for raw in text.replace("；", "\n").replace(";", "\n").replace("，", "\n").replace(",", "\n").splitlines():
        raw = raw.strip(" 　\t\r\n0123456789.、")
        if raw:
            parts.append(raw)
    return parts

