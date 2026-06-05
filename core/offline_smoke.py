"""Offline end-to-end smoke test used by packaged EXE builds."""
from __future__ import annotations

import json
import os
import socket
import tempfile
import time
from contextlib import contextmanager

from core.export_word import export_text_to_docx, export_text_to_txt
from core.formula_engine import FormulaEngine
from core.lab_engine import LabEngine
from core.order_engine import OrderEngine
from core.patient_context import PatientContext
from core.qc_checker import QCChecker
from core.renderer import RecordRenderer
from core.session_store import SessionStore


DOC_KINDS = [
    "admission_history",
    "first_course",
    "first_attending_round",
    "first_chief_round",
    "routine_attending_round",
]


@contextmanager
def _network_disabled():
    original_socket = socket.socket
    original_create_connection = socket.create_connection

    def fail_socket(*args, **kwargs):
        raise RuntimeError("offline smoke test forbids network sockets")

    socket.socket = fail_socket
    socket.create_connection = fail_socket
    try:
        yield
    finally:
        socket.socket = original_socket
        socket.create_connection = original_create_connection


def build_smoke_context() -> PatientContext:
    ctx = PatientContext()
    ctx.patient_basic.name = "测试患者"
    ctx.patient_basic.gender = "女"
    ctx.patient_basic.age = "68岁"
    ctx.patient_basic.bed_no = "12"
    ctx.patient_basic.hospital_no = "ZY20260524001"
    ctx.patient_basic.admission_date = "2026-05-24"
    ctx.patient_basic.record_date = "2026-05-24"
    ctx.history.chief_complaint = "胃癌术后乏力、纳差1月"
    ctx.history.present_illness = (
        "患者既往胃癌术后，近1月乏力、纳差、腹胀，伴活动后气促，"
        "为进一步中西医结合治疗入院。"
    )
    ctx.history.past_history = "高血压病史，否认明确药物过敏史。"
    ctx.exam.physical_exam = "神清，精神可，贫血貌，腹软，无明显压痛。"
    ctx.exam.special_exam = "腹部术后瘢痕可见，未触及明显包块。"
    ctx.tcm_observation.appetite = "纳差"
    ctx.tcm_observation.sleep = "一般"
    ctx.tcm_observation.stool = "大便偏干"
    ctx.tcm_observation.tongue = "淡"
    ctx.tcm_observation.coating = "薄白"
    ctx.tcm_observation.pulse = "细弱"
    ctx.diagnosis.tcm_diagnosis = "癌病"
    ctx.diagnosis.tcm_syndrome = "脾虚气滞证"
    ctx.diagnosis.western_diagnoses = [
        "胃恶性肿瘤术后",
        "肿瘤相关贫血",
        "低蛋白血症",
        "尿路感染可能",
    ]
    ctx.labs_raw = (
        "2026-05-22 血红蛋白82g/L↓，白蛋白28.0g/L↓，CRP38mg/L↑；\n"
        "2026-05-24 血红蛋白75g/L↓，白蛋白24.2g/L↓，血淀粉酶145U/L↑，"
        "脂肪酶417U/L↑，AST44U/L↑，ALT17U/L，CRP17.91mg/L↑，"
        "降钙素原0.086ng/ml↑，尿白细胞酯酶3+，尿亚硝酸盐+，尿白细胞523/uL↑；"
    )
    ctx.orders_raw = (
        "注射用头孢替安1g q12h 静脉点滴；盐酸雷尼替丁50mg q12h 静脉点滴；"
        "人血白蛋白10g 静脉点滴；氯化钾颗粒1g 口服；康艾注射液60ml qd 静脉点滴；"
    )
    ctx.treatment.tcm_formula_raw = "黄芪30g 党参15g 白术12g 茯苓15g 陈皮6g 半夏9g 甘草6g"
    ctx.daily_status.symptoms_today = "乏力、纳差，腹胀较前稍缓解"
    ctx.daily_status.vital_signs = "生命体征平稳"
    ctx.daily_status.physical_exam_today = "腹软，无明显压痛，双下肢无明显水肿"
    ctx.daily_status.treatment_response = "经抗感染、营养支持及中医辨证治疗后症状较前略有改善"
    return ctx


def run_offline_smoke(output_dir: str = "") -> dict:
    started = time.time()
    output_dir = output_dir or os.path.join(tempfile.gettempdir(), "MedicalRecordAssistantSmoke")
    os.makedirs(output_dir, exist_ok=True)
    ctx = build_smoke_context()

    with _network_disabled():
        lab = LabEngine().analyze(ctx.labs_raw)
        order = OrderEngine().analyze(ctx.orders_raw)
        formula = FormulaEngine().analyze(
            ctx.treatment.tcm_formula_raw,
            syndrome=ctx.diagnosis.tcm_syndrome,
        )
        renderer = RecordRenderer()
        qc = QCChecker()
        documents = {}
        qc_counts = {}
        for kind in DOC_KINDS:
            content = renderer.render(kind, ctx)
            documents[kind] = content
            qc_counts[kind] = len(qc.check(kind, content, ctx))

        db_path = os.path.join(output_dir, "smoke_sessions.db")
        store = SessionStore(db_path=db_path)
        try:
            sid = store.create_session_from_context(ctx) if hasattr(store, "create_session_from_context") else None
            if sid is None:
                from core.session_models import AdmissionSession

                session = AdmissionSession(
                    patient_name=ctx.patient_basic.name,
                    gender=ctx.patient_basic.gender,
                    age=ctx.patient_basic.age,
                    medical_record_no=ctx.patient_basic.hospital_no,
                    admission_date=ctx.patient_basic.admission_date,
                    chief_complaint=ctx.history.chief_complaint,
                    present_illness=ctx.history.present_illness,
                    diagnoses=ctx.diagnosis.western_diagnoses,
                )
                sid = store.create_session(session)
            store.save_session_context(sid, ctx)
            store.save_note(sid, "first_course", documents["first_course"])
            loaded = store.get_session_context(sid)
            sqlite_ok = bool(loaded and loaded.patient_basic.name == ctx.patient_basic.name)
        finally:
            store.close()

        all_text = "\n\n".join(documents[k] for k in DOC_KINDS)
        txt_path = export_text_to_txt(os.path.join(output_dir, "smoke_records.txt"), all_text)
        docx_path = export_text_to_docx(os.path.join(output_dir, "smoke_records.docx"), all_text, title="离线自检文书")

    checks = {
        "lab_white_albumin_detected": "白蛋白24.2g/L明显降低" in lab.abnormal_summary,
        "lab_pancreas_logic": "本次未见尿淀粉酶" in lab.abnormal_summary,
        "pct_not_overcalled": "降钙素原升高" not in lab.abnormal_summary,
        "orders_detected": bool(order.categories) and "抗感染" in order.treatment_summary,
        "formula_detected": "益气健脾" in formula.concise_explanation,
        "five_documents_generated": all(len(documents[k]) > 80 for k in DOC_KINDS),
        "chief_round_layer": "主任医师" in documents["first_chief_round"] and "预后" in documents["first_chief_round"],
        "txt_exported": os.path.exists(txt_path) and os.path.getsize(txt_path) > 100,
        "docx_exported": os.path.exists(docx_path) and os.path.getsize(docx_path) > 100,
        "sqlite_saved_loaded": sqlite_ok,
    }
    success = all(checks.values())
    report = {
        "success": success,
        "elapsed_seconds": round(time.time() - started, 3),
        "output_dir": output_dir,
        "txt_path": txt_path,
        "docx_path": docx_path,
        "sqlite_path": db_path,
        "checks": checks,
        "lab_abnormal_count": len(lab.abnormal_items),
        "lab_summary_preview": lab.abnormal_summary[:500],
        "order_summary": order.treatment_summary,
        "formula_summary": formula.concise_explanation,
        "document_lengths": {k: len(v) for k, v in documents.items()},
        "qc_counts": qc_counts,
    }
    report_path = os.path.join(output_dir, "smoke_report.json")
    with open(report_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    report["report_path"] = report_path
    return report
