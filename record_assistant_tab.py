"""Integrated medical-record writing tab for the Tkinter app."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from core.export_word import export_text_to_docx, export_text_to_txt
from core.patient_context import PatientContext, split_diagnoses
from core.qc_checker import QCChecker
from core.quick_input import split_quick_input
from core.renderer import DOC_TITLES, RecordRenderer
from core.session_models import AdmissionSession, today_iso


DOC_KINDS = [
    "admission_history",
    "first_course",
    "first_attending_round",
    "first_chief_round",
    "routine_attending_round",
]


class RecordAssistantTab(ttk.Frame):
    def __init__(self, parent, app, status_var):
        super().__init__(parent)
        self.app = app
        self.status_var = status_var
        self.renderer = RecordRenderer()
        self.qc = QCChecker()
        self.outputs = {}
        self.basic_vars = {}
        self.tcm_vars = {}
        self.daily_widgets = {}
        self._build_ui()

    def _build_ui(self):
        ctrl = ttk.Frame(self)
        ctrl.pack(fill=tk.X, padx=6, pady=(6, 2))
        ttk.Button(ctrl, text="保存患者", command=self.on_save_context).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="加载当前", command=self.on_load_context).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="拆分快速粘贴", command=self.on_split_quick_input).pack(side=tk.LEFT, padx=8)
        ttk.Button(ctrl, text="生成全部", command=self.on_generate_all).pack(side=tk.LEFT, padx=8)
        for kind in DOC_KINDS:
            ttk.Button(ctrl, text=DOC_TITLES[kind].replace("记录", ""), command=lambda k=kind: self.on_generate(k)).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="复制当前", command=self.on_copy_current).pack(side=tk.RIGHT, padx=2)
        ttk.Button(ctrl, text="导出Word", command=self.on_export_word).pack(side=tk.RIGHT, padx=2)
        ttk.Button(ctrl, text="导出TXT", command=self.on_export_txt).pack(side=tk.RIGHT, padx=2)
        ttk.Button(ctrl, text="历史", command=self.on_view_history).pack(side=tk.RIGHT, padx=2)

        paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=4)

        left = ttk.Notebook(paned)
        self.quick_text = self._add_text_tab(left, "快速粘贴", "可把病史、今日病情、化验、医嘱、中药处方混合粘贴；可点“拆分快速粘贴”查看分栏，专栏内容优先。")
        self._build_basic_tab(left)
        self.history_text = self._add_text_tab(left, "病史粘贴", "粘贴主诉、现病史、既往史、个人史、家族史、过敏史、体格检查、辅助检查、诊断等原文。")
        self.lab_text = self._add_text_tab(left, "化验单粘贴", "粘贴化验单原文，可包含多日期、多列、上下箭头、H/L、参考范围等。")
        self.order_text = self._add_text_tab(left, "医嘱粘贴", "粘贴长期医嘱、临时医嘱或治疗医嘱原文。")
        self.formula_text = self._add_text_tab(left, "中药处方", "粘贴中药处方原文，例如：黄芪30g 党参15g 白术12g 茯苓15g 陈皮6g 半夏9g 甘草6g")
        self._build_daily_tab(left)
        paned.add(left, weight=1)

        right = ttk.Notebook(paned)
        for kind in DOC_KINDS:
            frame = ttk.Frame(right)
            txt = ScrolledText(frame, wrap=tk.WORD, font=("Microsoft YaHei", 11), undo=True)
            txt.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
            self.outputs[kind] = txt
            right.add(frame, text=DOC_TITLES[kind])
        qc_frame = ttk.Frame(right)
        self.qc_text = ScrolledText(qc_frame, wrap=tk.WORD, font=("Microsoft YaHei", 10), undo=True, height=8)
        self.qc_text.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        right.add(qc_frame, text="质控提醒")
        self.output_nb = right
        paned.add(right, weight=1)

    def _build_basic_tab(self, nb):
        frame = ttk.Frame(nb)
        rows = [
            ("姓名", "name"), ("性别", "gender"), ("年龄", "age"),
            ("床号", "bed_no"), ("住院号", "hospital_no"),
            ("入院日期", "admission_date"), ("记录日期", "record_date"),
            ("主治医师", "attending_doctor"), ("主任医师", "chief_doctor"),
        ]
        for i, (label, key) in enumerate(rows):
            ttk.Label(frame, text=label).grid(row=i // 3, column=(i % 3) * 2, sticky=tk.W, padx=4, pady=4)
            var = tk.StringVar(value=today_iso() if key == "record_date" else "")
            self.basic_vars[key] = var
            ttk.Entry(frame, textvariable=var, width=18).grid(row=i // 3, column=(i % 3) * 2 + 1, sticky=tk.EW, padx=4, pady=4)
        for col in range(6):
            frame.columnconfigure(col, weight=1)

        diag_frame = ttk.LabelFrame(frame, text="诊断")
        diag_frame.grid(row=4, column=0, columnspan=6, sticky=tk.NSEW, padx=4, pady=4)
        diag_frame.columnconfigure(1, weight=1)
        ttk.Label(diag_frame, text="西医诊断").grid(row=0, column=0, sticky=tk.NW, padx=4, pady=4)
        self.western_diag_text = ScrolledText(diag_frame, height=4, wrap=tk.WORD, font=("Microsoft YaHei", 10))
        self.western_diag_text.grid(row=0, column=1, sticky=tk.NSEW, padx=4, pady=4)
        ttk.Label(diag_frame, text="中医诊断").grid(row=1, column=0, sticky=tk.W, padx=4, pady=4)
        self.tcm_vars["tcm_diagnosis"] = tk.StringVar()
        ttk.Entry(diag_frame, textvariable=self.tcm_vars["tcm_diagnosis"]).grid(row=1, column=1, sticky=tk.EW, padx=4, pady=4)
        ttk.Label(diag_frame, text="证型").grid(row=2, column=0, sticky=tk.W, padx=4, pady=4)
        self.tcm_vars["tcm_syndrome"] = tk.StringVar(value="脾虚气滞证")
        ttk.Entry(diag_frame, textvariable=self.tcm_vars["tcm_syndrome"]).grid(row=2, column=1, sticky=tk.EW, padx=4, pady=4)

        tcm_frame = ttk.LabelFrame(frame, text="中医四诊")
        tcm_frame.grid(row=5, column=0, columnspan=6, sticky=tk.NSEW, padx=4, pady=4)
        labels = [("纳食", "appetite"), ("睡眠", "sleep"), ("小便", "urine"), ("大便", "stool"), ("舌象", "tongue"), ("苔象", "coating"), ("脉象", "pulse")]
        for i, (label, key) in enumerate(labels):
            ttk.Label(tcm_frame, text=label).grid(row=i // 2, column=(i % 2) * 2, sticky=tk.W, padx=4, pady=4)
            self.tcm_vars[key] = tk.StringVar()
            ttk.Entry(tcm_frame, textvariable=self.tcm_vars[key], width=28).grid(row=i // 2, column=(i % 2) * 2 + 1, sticky=tk.EW, padx=4, pady=4)
        tcm_frame.columnconfigure(1, weight=1)
        tcm_frame.columnconfigure(3, weight=1)

        nb.add(frame, text="患者资料")

    def _build_daily_tab(self, nb):
        frame = ttk.Frame(nb)
        fields = [
            ("今日症状变化", "symptoms_today"),
            ("生命体征", "vital_signs"),
            ("饮食睡眠二便/出入量", "intake_output"),
            ("今日查体", "physical_exam_today"),
            ("新影像/检查", "new_imaging"),
            ("培养/药敏", "culture_results"),
            ("治疗反应", "treatment_response"),
            ("医生意见补充", "doctor_opinion"),
        ]
        for i, (label, key) in enumerate(fields):
            box = ttk.LabelFrame(frame, text=label)
            box.grid(row=i // 2, column=i % 2, sticky=tk.NSEW, padx=4, pady=4)
            txt = ScrolledText(box, wrap=tk.WORD, height=4, font=("Microsoft YaHei", 10))
            txt.pack(fill=tk.BOTH, expand=True, padx=3, pady=3)
            self.daily_widgets[key] = txt
        for row in range(4):
            frame.rowconfigure(row, weight=1)
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        nb.add(frame, text="今日病情")

    def _add_text_tab(self, nb, title, placeholder):
        frame = ttk.Frame(nb)
        ttk.Label(frame, text=placeholder, foreground="#555").pack(fill=tk.X, padx=6, pady=(4, 0))
        txt = ScrolledText(frame, wrap=tk.WORD, font=("Microsoft YaHei", 10), undo=True)
        txt.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        nb.add(frame, text=title)
        return txt

    def collect_context(self) -> PatientContext:
        ctx = PatientContext()
        quick = split_quick_input(_text(self.quick_text))
        b = ctx.patient_basic
        for key, var in self.basic_vars.items():
            setattr(b, key, var.get().strip())
        ctx.history.raw_text = _text(self.history_text) or quick.history
        ctx.labs_raw = _text(self.lab_text) or quick.labs
        ctx.orders_raw = _text(self.order_text) or quick.orders
        ctx.treatment.tcm_formula_raw = _text(self.formula_text) or quick.formula
        ctx.diagnosis.western_diagnoses = split_diagnoses(_text(self.western_diag_text))
        ctx.diagnosis.tcm_diagnosis = self.tcm_vars["tcm_diagnosis"].get().strip()
        ctx.diagnosis.tcm_syndrome = self.tcm_vars["tcm_syndrome"].get().strip()
        for key in ("appetite", "sleep", "urine", "stool", "tongue", "coating", "pulse"):
            setattr(ctx.tcm_observation, key, self.tcm_vars[key].get().strip())
        for key, widget in self.daily_widgets.items():
            setattr(ctx.daily_status, key, _text(widget))
        if quick.daily and not ctx.daily_status.symptoms_today:
            ctx.daily_status.symptoms_today = quick.daily
        ctx.daily_status.new_labs = ctx.labs_raw
        ctx.ensure_dates()
        return ctx

    def on_split_quick_input(self):
        quick = split_quick_input(_text(self.quick_text))
        if not any([quick.history, quick.labs, quick.orders, quick.formula, quick.daily]):
            messagebox.showinfo("快速粘贴", "快速粘贴栏暂无可拆分内容。")
            return
        changed = []
        for label, widget, value in [
            ("病史", self.history_text, quick.history),
            ("化验", self.lab_text, quick.labs),
            ("医嘱", self.order_text, quick.orders),
            ("中药处方", self.formula_text, quick.formula),
        ]:
            if value:
                _merge_text(widget, value)
                changed.append(label)
        if quick.daily:
            _merge_text(self.daily_widgets["symptoms_today"], quick.daily)
            changed.append("今日病情")
        self.status_var.set("快速粘贴已拆分到：{0}".format("、".join(changed) if changed else "未识别内容"))

    def apply_context(self, ctx: PatientContext):
        for key, var in self.basic_vars.items():
            var.set(getattr(ctx.patient_basic, key, "") or "")
        _set(self.quick_text, "")
        _set(self.history_text, ctx.history.raw_text)
        _set(self.lab_text, ctx.labs_raw)
        _set(self.order_text, ctx.orders_raw)
        _set(self.formula_text, ctx.treatment.tcm_formula_raw)
        _set(self.western_diag_text, "\n".join(ctx.diagnosis.western_diagnoses))
        self.tcm_vars["tcm_diagnosis"].set(ctx.diagnosis.tcm_diagnosis)
        self.tcm_vars["tcm_syndrome"].set(ctx.diagnosis.tcm_syndrome)
        for key in ("appetite", "sleep", "urine", "stool", "tongue", "coating", "pulse"):
            self.tcm_vars[key].set(getattr(ctx.tcm_observation, key, ""))
        for key, widget in self.daily_widgets.items():
            _set(widget, getattr(ctx.daily_status, key, ""))

    def on_generate_all(self):
        for kind in DOC_KINDS:
            self.on_generate(kind, save_note=False)
        self._save_generated_notes()
        self.status_var.set("五类病历文书已生成")

    def on_generate(self, kind, save_note=True):
        ctx = self.collect_context()
        try:
            text = self.renderer.render(kind, ctx)
        except Exception as e:
            messagebox.showerror("生成失败", str(e))
            return
        _set(self.outputs[kind], text)
        related = {k: _text(w) for k, w in self.outputs.items()}
        reminders = self.qc.check(kind, text, ctx, related_docs=related)
        _set(self.qc_text, self.qc.format(reminders))
        if save_note:
            self._save_generated_notes(kinds=[kind])
        self.status_var.set("{0}已生成".format(DOC_TITLES[kind]))

    def on_save_context(self):
        if self.app.session_store is None:
            messagebox.showerror("会话存储不可用", getattr(self.app, "_session_err", ""))
            return
        ctx = self.collect_context()
        sid = self._ensure_session(ctx)
        self.app.session_store.save_session_context(sid, ctx)
        self.app._refresh_session_label()
        self.status_var.set("患者资料已保存到当前会话")

    def on_load_context(self):
        if self.app.session_store is None or self.app.current_session_id is None:
            messagebox.showinfo("无当前会话", "请先新建或切换会话。")
            return
        ctx = self.app.session_store.get_session_context(self.app.current_session_id)
        if ctx is None:
            messagebox.showinfo("未保存", "当前会话暂无病历书写资料。")
            return
        self.apply_context(ctx)
        self.status_var.set("已加载当前会话资料")

    def on_copy_current(self):
        text = self._current_output_text()
        if not text.strip():
            return
        root = self.winfo_toplevel()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        self.status_var.set("已复制当前输出")

    def on_export_txt(self):
        text = self._current_output_text()
        if not text.strip():
            messagebox.showinfo("无内容", "当前输出为空。")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text", "*.txt")])
        if path:
            export_text_to_txt(path, text)
            self.status_var.set("已导出 TXT：{0}".format(path))

    def on_export_word(self):
        text = self._current_output_text()
        if not text.strip():
            messagebox.showinfo("无内容", "当前输出为空。")
            return
        path = filedialog.asksaveasfilename(defaultextension=".docx", filetypes=[("Word", "*.docx")])
        if path:
            export_text_to_docx(path, text, title=self._current_title())
            self.status_var.set("已导出 Word：{0}".format(path))

    def on_view_history(self):
        if self.app.session_store is None or self.app.current_session_id is None:
            messagebox.showinfo("无当前会话", "请先新建或切换会话。")
            return
        notes = self.app.session_store.list_notes(self.app.current_session_id)
        win = tk.Toplevel(self)
        win.title("历史记录")
        win.geometry("760x520")
        txt = ScrolledText(win, wrap=tk.WORD, font=("Microsoft YaHei", 10))
        txt.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        if not notes:
            txt.insert(tk.END, "暂无历史生成记录。")
        for note in notes:
            txt.insert(tk.END, "【{0}】{1}\n{2}\n\n".format(note["kind"], note["created_at"], note["content"]))

    def _ensure_session(self, ctx: PatientContext) -> int:
        if self.app.current_session_id is not None:
            s = self.app.session_store.get_session(self.app.current_session_id)
            if s:
                s.patient_name = ctx.patient_basic.name or s.patient_name
                s.gender = ctx.patient_basic.gender or s.gender
                s.age = ctx.patient_basic.age or s.age
                s.medical_record_no = ctx.patient_basic.hospital_no or s.medical_record_no
                s.admission_date = ctx.patient_basic.admission_date or s.admission_date
                s.chief_complaint = ctx.history.chief_complaint or s.chief_complaint
                s.present_illness = ctx.history.present_illness or s.present_illness
                s.diagnoses = ctx.diagnosis.western_diagnoses or s.diagnoses
                self.app.session_store.update_session(s)
                return self.app.current_session_id
        s = AdmissionSession(
            patient_name=ctx.patient_basic.name or "未命名患者",
            gender=ctx.patient_basic.gender,
            age=ctx.patient_basic.age,
            medical_record_no=ctx.patient_basic.hospital_no,
            admission_date=ctx.patient_basic.admission_date or today_iso(),
            diagnoses=ctx.diagnosis.western_diagnoses,
        )
        sid = self.app.session_store.create_session(s)
        self.app.current_session_id = sid
        return sid

    def _save_generated_notes(self, kinds=None):
        if self.app.session_store is None or self.app.current_session_id is None:
            return
        kinds = kinds or DOC_KINDS
        for kind in kinds:
            text = _text(self.outputs[kind])
            if text.strip():
                self.app.session_store.save_note(self.app.current_session_id, kind, text)

    def _current_kind(self):
        idx = self.output_nb.index(self.output_nb.select())
        if 0 <= idx < len(DOC_KINDS):
            return DOC_KINDS[idx]
        return DOC_KINDS[0]

    def _current_title(self):
        return DOC_TITLES.get(self._current_kind(), "病历文书")

    def _current_output_text(self):
        return _text(self.outputs.get(self._current_kind()))


def _text(widget) -> str:
    if widget is None:
        return ""
    return widget.get("1.0", tk.END).rstrip("\n")


def _set(widget, text: str) -> None:
    widget.delete("1.0", tk.END)
    widget.insert("1.0", text or "")


def _merge_text(widget, text: str) -> None:
    text = (text or "").strip()
    if not text:
        return
    existing = _text(widget)
    if text in existing:
        return
    if existing:
        widget.insert(tk.END, "\n" + text)
    else:
        _set(widget, text)
