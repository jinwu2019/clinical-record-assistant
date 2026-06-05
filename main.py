"""
医疗智能分析系统 - 主程序入口
Medical Analysis System - Main Entry (tkinter版，兼容Win7 / Python 3.8)
"""
import sys
import os
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from tkinter.scrolledtext import ScrolledText

# 确保项目根目录在 sys.path 中
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from core.order_processor import OrderProcessor
from core.lab_analyzer import LabAnalyzer
from core.lab_engine import LabEngine
from core.tcm_analyzer import TCMAnalyzer
from core.session_models import AdmissionSession, today_iso
from core.session_store import SessionStore
from record_assistant_tab import RecordAssistantTab


# ─────────────────────────────────────────
# 通用工具
# ─────────────────────────────────────────

def _set_clipboard(root, text):
    """将文本写入剪贴板"""
    root.clipboard_clear()
    root.clipboard_append(text)
    root.update()  # 必须 update，否则 Win7 下剪贴板内容可能丢失


def _get_text(widget):
    """从 ScrolledText 获取完整文本"""
    return widget.get("1.0", tk.END).rstrip("\n")


def _set_text(widget, text):
    """设置 ScrolledText 内容"""
    widget.configure(state=tk.NORMAL)
    widget.delete("1.0", tk.END)
    widget.insert("1.0", text)


# ─────────────────────────────────────────
# 医嘱处理 Tab
# ─────────────────────────────────────────

class OrderTab(ttk.Frame):
    def __init__(self, parent, status_var, app=None):
        super().__init__(parent)
        self.status_var = status_var
        self.app = app
        try:
            self.processor = OrderProcessor()
            self._load_ok = True
        except Exception as e:
            self._load_ok = False
            self._load_err = str(e)

        self._build_ui()

    def _build_ui(self):
        # 顶部控制栏
        ctrl = ttk.Frame(self)
        ctrl.pack(fill=tk.X, padx=6, pady=(6, 2))
        ttk.Label(ctrl, text="输出模式：").pack(side=tk.LEFT)
        self.mode_var = tk.StringVar(value="首程")
        cb = ttk.Combobox(
            ctrl,
            textvariable=self.mode_var,
            values=["首程", "首主治", "首主任", "出院小结"],
            state="readonly",
            width=10,
        )
        cb.pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(ctrl, text="一键分析", command=self.on_run).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="复制输出", command=self.on_copy).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="清空输入", command=self.on_clear).pack(side=tk.LEFT, padx=2)

        # 主区域（左右分割）
        paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=4)

        left_frame = ttk.LabelFrame(paned, text="医嘱原文")
        self.input_text = ScrolledText(
            left_frame, wrap=tk.WORD, font=("Microsoft YaHei", 11),
            undo=True,
        )
        self.input_text.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.input_text.insert(
            "1.0",
            "粘贴医嘱原文，例如：\n"
            "阿司匹林肠溶片 100mg qd po\n"
            "美托洛尔缓释片 47.5mg qd po\n"
            "缬沙坦胶囊 80mg qd po",
        )
        paned.add(left_frame, weight=1)

        right_frame = ttk.LabelFrame(paned, text="分析结果")
        self.output_text = ScrolledText(
            right_frame, wrap=tk.WORD, font=("Microsoft YaHei", 11),
            state=tk.NORMAL,
        )
        self.output_text.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        paned.add(right_frame, weight=1)

    def on_run(self):
        if not self._load_ok:
            messagebox.showerror("模块加载失败", self._load_err)
            return
        text = _get_text(self.input_text)
        if not text.strip():
            return
        try:
            mode = self.mode_var.get()
            result = self.processor.process_orders_text(text, mode=mode)
            _set_text(self.output_text, result)
            self.status_var.set("医嘱分析完成")
            # 若有当前会话，保存当日医嘱结构化快照
            if self.app is not None:
                try:
                    self.app.save_orders_to_current_session(
                        self.processor.parse_orders_structured(text)
                    )
                except Exception:
                    pass
        except Exception as e:
            messagebox.showerror("分析出错", str(e))

    def on_copy(self):
        text = _get_text(self.output_text)
        if text.strip():
            _set_clipboard(self.winfo_toplevel(), text)
            self.status_var.set("已复制到剪贴板")

    def on_clear(self):
        self.input_text.delete("1.0", tk.END)


# ─────────────────────────────────────────
# 检验分析 Tab
# ─────────────────────────────────────────

class LabTab(ttk.Frame):
    def __init__(self, parent, status_var, app=None):
        super().__init__(parent)
        self.status_var = status_var
        self.app = app
        try:
            self.analyzer = LabAnalyzer()
            self.display_engine = LabEngine()
            self._load_ok = True
        except Exception as e:
            self._load_ok = False
            self._load_err = str(e)

        self._build_ui()

    def _build_ui(self):
        # 顶部按钮
        ctrl = ttk.Frame(self)
        ctrl.pack(fill=tk.X, padx=6, pady=(6, 2))
        ttk.Button(ctrl, text="一键分析", command=self.on_run).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="复制输出", command=self.on_copy).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="清空输入", command=self.on_clear).pack(side=tk.LEFT, padx=2)

        # 主区域
        paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=4)

        left_frame = ttk.LabelFrame(paned, text="检验结果输入")
        self.input_text = ScrolledText(
            left_frame, wrap=tk.WORD, font=("Microsoft YaHei", 11),
            undo=True,
        )
        self.input_text.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.input_text.insert(
            "1.0",
            "粘贴检验结果，例如：\n"
            "肌酐 452 μmol/L,尿素 28 mmol/L,钾 6.1 mmol/L,"
            "二氧化碳 17 mmol/L,血红蛋白 72 g/L",
        )
        paned.add(left_frame, weight=1)

        right_outer = ttk.Frame(paned)
        right_frame = ttk.LabelFrame(right_outer, text="分析结果")
        self.output_text = ScrolledText(
            right_frame, wrap=tk.WORD, font=("Microsoft YaHei", 11),
            state=tk.NORMAL,
        )
        self.output_text.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        right_frame.pack(fill=tk.BOTH, expand=True)

        # 触发要素区域（较小高度）
        trig_frame = ttk.LabelFrame(right_outer, text="触发要素")
        self.trigger_text = ScrolledText(
            trig_frame, wrap=tk.WORD, font=("Microsoft YaHei", 10),
            height=3,
        )
        self.trigger_text.pack(fill=tk.X, padx=4, pady=2)
        trig_frame.pack(fill=tk.X, pady=(2, 0))
        paned.add(right_outer, weight=1)

    def on_run(self):
        if not self._load_ok:
            messagebox.showerror("模块加载失败", self._load_err)
            return
        text = _get_text(self.input_text)
        if not text.strip():
            return
        try:
            analysis = self.display_engine.analyze(text)
            report = analysis.abnormal_summary
            if analysis.trend_summary:
                report += "\n\n" + analysis.trend_summary
            triggers = _format_lab_triggers(analysis)
            _set_text(self.output_text, report)
            _set_text(self.trigger_text, triggers)
            self.status_var.set("检验分析完成")
            # 若有当前会话，保存当日检验结构化快照
            if self.app is not None:
                try:
                    self.app.save_labs_to_current_session(
                        self.analyzer.parse_lab_structured(text)
                    )
                except Exception:
                    pass
        except Exception as e:
            messagebox.showerror("分析出错", str(e))

    def on_copy(self):
        text = _get_text(self.output_text)
        if text.strip():
            _set_clipboard(self.winfo_toplevel(), text)
            self.status_var.set("已复制到剪贴板")

    def on_clear(self):
        self.input_text.delete("1.0", tk.END)


# ─────────────────────────────────────────
# 中药方解 Tab
# ─────────────────────────────────────────

class TCMTab(ttk.Frame):
    def __init__(self, parent, status_var):
        super().__init__(parent)
        self.status_var = status_var
        try:
            self.analyzer = TCMAnalyzer()
            self._load_ok = True
        except Exception as e:
            self._load_ok = False
            self._load_err = str(e)

        self._build_ui()

    def _build_ui(self):
        ctrl = ttk.Frame(self)
        ctrl.pack(fill=tk.X, padx=6, pady=(6, 2))
        ttk.Button(ctrl, text="一键方解", command=self.on_run).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="复制输出", command=self.on_copy).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="清空输入", command=self.on_clear).pack(side=tk.LEFT, padx=2)

        paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=4)

        left_frame = ttk.LabelFrame(paned, text="处方输入")
        self.input_text = ScrolledText(
            left_frame, wrap=tk.WORD, font=("Microsoft YaHei", 11),
            undo=True,
        )
        self.input_text.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.input_text.insert(
            "1.0",
            "粘贴中药处方，例如：\n"
            "太子参（溯源）30克 麦冬（溯源）15克 黄芪□（溯源）20克 白茯苓□（溯源）30克",
        )
        paned.add(left_frame, weight=1)

        right_frame = ttk.LabelFrame(paned, text="方解输出")
        self.output_text = ScrolledText(
            right_frame, wrap=tk.WORD, font=("Microsoft YaHei", 11),
            state=tk.NORMAL,
        )
        self.output_text.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        paned.add(right_frame, weight=1)

    def on_run(self):
        if not self._load_ok:
            messagebox.showerror("模块加载失败", self._load_err)
            return
        text = _get_text(self.input_text)
        if not text.strip():
            return
        try:
            result = self.analyzer.analyze(text)
            _set_text(self.output_text, result)
            self.status_var.set("方解生成完成")
        except Exception as e:
            messagebox.showerror("分析出错", str(e))

    def on_copy(self):
        text = _get_text(self.output_text)
        if text.strip():
            _set_clipboard(self.winfo_toplevel(), text)
            self.status_var.set("已复制到剪贴板")

    def on_clear(self):
        self.input_text.delete("1.0", tk.END)


# ─────────────────────────────────────────
# 会话相关对话框
# ─────────────────────────────────────────

class NewSessionDialog(tk.Toplevel):
    """新建住院会话：收集基本信息。"""
    def __init__(self, parent):
        super().__init__(parent)
        self.title("新建住院会话")
        self.transient(parent)
        self.grab_set()
        self.resizable(False, False)
        self.result = None

        frm = ttk.Frame(self, padding=12)
        frm.pack(fill=tk.BOTH, expand=True)

        self.v_name = tk.StringVar()
        self.v_gender = tk.StringVar(value="男")
        self.v_age = tk.StringVar()
        self.v_mrn = tk.StringVar()
        self.v_adm = tk.StringVar(value=today_iso())

        rows = [
            ("姓名*", self.v_name),
            ("性别", self.v_gender),
            ("年龄", self.v_age),
            ("住院号", self.v_mrn),
            ("入院日期 (YYYY-MM-DD)", self.v_adm),
        ]
        for i, (label, var) in enumerate(rows):
            ttk.Label(frm, text=label).grid(row=i, column=0, sticky=tk.W, pady=3)
            if label == "性别":
                cb = ttk.Combobox(frm, textvariable=var, values=["男", "女"],
                                  state="readonly", width=28)
                cb.grid(row=i, column=1, sticky=tk.W, padx=6, pady=3)
            else:
                ttk.Entry(frm, textvariable=var, width=30).grid(
                    row=i, column=1, sticky=tk.W, padx=6, pady=3)

        btns = ttk.Frame(frm)
        btns.grid(row=len(rows), column=0, columnspan=2, pady=(10, 0))
        ttk.Button(btns, text="确定", command=self._ok).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="取消", command=self._cancel).pack(side=tk.LEFT, padx=4)

        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())

    def _ok(self):
        name = self.v_name.get().strip()
        if not name:
            messagebox.showwarning("必填项", "请填写患者姓名。", parent=self)
            return
        self.result = (
            name, self.v_gender.get().strip(), self.v_age.get().strip(),
            self.v_mrn.get().strip(), self.v_adm.get().strip(),
        )
        self.destroy()

    def _cancel(self):
        self.destroy()


class PickSessionDialog(tk.Toplevel):
    """在已有会话中选一个作为当前会话。"""
    def __init__(self, parent, sessions):
        super().__init__(parent)
        self.title("切换会话")
        self.transient(parent)
        self.grab_set()
        self.result = None
        self._sessions = sessions

        self.geometry("520x360")
        frm = ttk.Frame(self, padding=8)
        frm.pack(fill=tk.BOTH, expand=True)

        self.tree = ttk.Treeview(
            frm, columns=("name", "mrn", "admit", "dx"),
            show="headings", height=12,
        )
        self.tree.heading("name", text="姓名")
        self.tree.heading("mrn", text="住院号")
        self.tree.heading("admit", text="入院日期")
        self.tree.heading("dx", text="初步诊断")
        self.tree.column("name", width=90)
        self.tree.column("mrn", width=100)
        self.tree.column("admit", width=100)
        self.tree.column("dx", width=200)
        self.tree.pack(fill=tk.BOTH, expand=True)

        for s in sessions:
            dx = "、".join(s.diagnoses[:2]) if s.diagnoses else ""
            self.tree.insert(
                "", tk.END, iid=str(s.id),
                values=(s.patient_name, s.medical_record_no, s.admission_date, dx),
            )

        btns = ttk.Frame(frm)
        btns.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(btns, text="选择", command=self._ok).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="取消", command=self.destroy).pack(side=tk.LEFT, padx=4)

        self.tree.bind("<Double-1>", lambda e: self._ok())

    def _ok(self):
        sel = self.tree.selection()
        if not sel:
            return
        self.result = int(sel[0])
        self.destroy()


class SnapshotViewer(tk.Toplevel):
    """查看当前会话的每日快照概览。"""
    def __init__(self, parent, snapshots):
        super().__init__(parent)
        self.title("当前会话 - 每日快照")
        self.transient(parent)
        self.geometry("720x480")

        text = ScrolledText(self, wrap=tk.WORD, font=("Microsoft YaHei", 10))
        text.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        if not snapshots:
            text.insert("1.0", "本会话尚无任何快照。\n"
                        "在医嘱/检验页点击「一键分析」即可自动保存当日快照。")
        else:
            for snap in snapshots:
                text.insert(tk.END, "═════ {0} ═════\n".format(snap.date))
                if snap.orders:
                    text.insert(tk.END, "医嘱 ({0} 条):\n".format(len(snap.orders)))
                    for o in snap.orders[:30]:
                        line = "  - {0} {1} {2} {3}".format(
                            o.drug, o.dose, o.freq, o.route,
                        ).rstrip()
                        text.insert(tk.END, line + "\n")
                    if len(snap.orders) > 30:
                        text.insert(tk.END, "  ... 共 {0} 条\n".format(len(snap.orders)))
                else:
                    text.insert(tk.END, "医嘱: （未记录）\n")

                if snap.labs and snap.labs.items:
                    abnormal = [it for it in snap.labs.items.values()
                                if it.status != "normal"]
                    text.insert(tk.END, "检验: 共 {0} 项，异常 {1} 项\n".format(
                        len(snap.labs.items), len(abnormal),
                    ))
                    for it in abnormal[:10]:
                        flag = {"high": "↑", "low": "↓", "critical": "危急"}.get(it.status, "")
                        text.insert(tk.END, "  · {0} {1}{2} {3}\n".format(
                            it.canonical_name, it.value, it.unit, flag,
                        ))
                else:
                    text.insert(tk.END, "检验: （未记录）\n")
                if snap.events:
                    text.insert(tk.END, "事件: {0}\n".format(snap.events))
                text.insert(tk.END, "\n")

        text.configure(state=tk.DISABLED)


# ─────────────────────────────────────────
# 主窗口
# ─────────────────────────────────────────

class MainApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("医疗智能分析系统 v3.0")
        self.geometry("1100x760")
        self.minsize(800, 540)

        # 尝试设置应用图标（可选，不影响运行）
        try:
            icon_path = os.path.join(_THIS_DIR, "icon.ico")
            if os.path.isfile(icon_path):
                self.iconbitmap(icon_path)
        except Exception:
            pass

        # 应用主题
        self._apply_style()

        # SessionStore + 当前会话
        try:
            self.session_store = SessionStore()
        except Exception as e:
            self.session_store = None
            self._session_err = str(e)
        self.current_session_id = None
        self.session_label_var = tk.StringVar(value="当前会话：（未选择）")

        # 状态栏变量
        self.status_var = tk.StringVar(value="就绪")

        # 顶栏：会话工具条
        self._build_session_bar()

        # 标签页
        nb = ttk.Notebook(self)
        nb.pack(fill=tk.BOTH, expand=True, padx=4, pady=(4, 0))

        self.record_tab = RecordAssistantTab(nb, app=self, status_var=self.status_var)
        nb.add(self.record_tab, text="  病历书写  ")

        self.order_tab = OrderTab(nb, self.status_var, app=self)
        nb.add(self.order_tab, text="  医嘱处理  ")

        self.lab_tab = LabTab(nb, self.status_var, app=self)
        nb.add(self.lab_tab, text="  检验分析  ")

        self.tcm_tab = TCMTab(nb, self.status_var)
        nb.add(self.tcm_tab, text="  中药方解  ")

        # 状态栏
        status_bar = ttk.Label(
            self,
            textvariable=self.status_var,
            relief=tk.SUNKEN,
            anchor=tk.W,
            padding=(4, 2),
        )
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    # ── 会话工具条 ─────────────────────────

    def _build_session_bar(self):
        bar = ttk.Frame(self)
        bar.pack(side=tk.TOP, fill=tk.X, padx=4, pady=(4, 0))

        ttk.Label(
            bar, textvariable=self.session_label_var,
            font=("Microsoft YaHei", 10, "bold"),
        ).pack(side=tk.LEFT, padx=(6, 10))

        ttk.Button(bar, text="新建会话", command=self.on_new_session).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="切换会话", command=self.on_switch_session).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="查看快照", command=self.on_view_snapshots).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="关闭会话", command=self.on_close_session).pack(side=tk.LEFT, padx=2)

    def _refresh_session_label(self):
        if self.current_session_id is None or self.session_store is None:
            self.session_label_var.set("当前会话：（未选择）")
            return
        s = self.session_store.get_session(self.current_session_id)
        if not s:
            self.session_label_var.set("当前会话：（会话不存在）")
            self.current_session_id = None
            return
        self.session_label_var.set("当前会话：{0}".format(s.display_title()))

    def on_new_session(self):
        if self.session_store is None:
            messagebox.showerror("会话存储不可用", getattr(self, "_session_err", ""))
            return
        dlg = NewSessionDialog(self)
        self.wait_window(dlg)
        if dlg.result is None:
            return
        name, gender, age, mrn, adm_date = dlg.result
        s = AdmissionSession(
            patient_name=name, gender=gender, age=age,
            medical_record_no=mrn,
            admission_date=adm_date or today_iso(),
        )
        sid = self.session_store.create_session(s)
        self.current_session_id = sid
        self._refresh_session_label()
        self.status_var.set("已新建会话：{0}".format(s.display_title()))

    def on_switch_session(self):
        if self.session_store is None:
            messagebox.showerror("会话存储不可用", getattr(self, "_session_err", ""))
            return
        sessions = self.session_store.list_sessions()
        if not sessions:
            messagebox.showinfo("无会话", "尚无任何会话，请先新建。")
            return
        dlg = PickSessionDialog(self, sessions)
        self.wait_window(dlg)
        if dlg.result is None:
            return
        self.current_session_id = dlg.result
        self._refresh_session_label()
        self.status_var.set("已切换会话")

    def on_view_snapshots(self):
        if self.session_store is None or self.current_session_id is None:
            messagebox.showinfo("无当前会话", "请先新建或切换到某个会话。")
            return
        snaps = self.session_store.list_daily_snapshots(self.current_session_id)
        SnapshotViewer(self, snaps)

    def on_close_session(self):
        if self.current_session_id is None:
            return
        self.current_session_id = None
        self._refresh_session_label()
        self.status_var.set("已关闭当前会话（会话数据仍保留在本地）")

    # ── 子标签页回调（保存结构化数据）──────

    def save_orders_to_current_session(self, structured_orders):
        if self.session_store is None or self.current_session_id is None:
            return
        self.session_store.upsert_daily_snapshot(
            self.current_session_id, today_iso(),
            orders=structured_orders,
        )
        self.status_var.set("医嘱已保存到当前会话（{0}）".format(today_iso()))

    def save_labs_to_current_session(self, lab_snapshot):
        if self.session_store is None or self.current_session_id is None:
            return
        self.session_store.upsert_daily_snapshot(
            self.current_session_id, today_iso(),
            labs=lab_snapshot,
        )
        self.status_var.set("检验已保存到当前会话（{0}）".format(today_iso()))

    def _apply_style(self):
        """设置界面风格（兼容Win7的安全设置）"""
        style = ttk.Style(self)
        # 优先使用 vista/winnative 主题（Win7可用）
        available = style.theme_names()
        for theme in ("vista", "winnative", "xpnative", "clam", "alt", "default"):
            if theme in available:
                try:
                    style.theme_use(theme)
                    break
                except Exception:
                    pass
        # 统一字体
        try:
            style.configure(".", font=("Microsoft YaHei", 10))
            style.configure("TNotebook.Tab", padding=(8, 4))
            style.configure("TLabelframe.Label", font=("Microsoft YaHei", 10, "bold"))
        except Exception:
            pass


def _format_lab_triggers(analysis):
    rows = []
    for it in analysis.abnormal_items:
        if it.uncertain:
            continue
        unit = it.unit or ""
        value = "%g" % it.value
        direction = "升高" if it.status == "high" else ("降低" if it.status == "low" else "异常")
        rows.append("{0}{1}{2}{3}".format(it.canonical_name, value, unit, direction))
        if len(rows) >= 8:
            break
    if not rows:
        return "触发要素：无明显异常"
    extra = ""
    if analysis.unparsed_lines:
        extra = "\n未解析原文：{0}行需人工核对".format(len(analysis.unparsed_lines))
    return "触发要素：{0}{1}".format("，".join(rows), extra)


def run_app():
    app = MainApp()
    app.mainloop()


if __name__ == "__main__":
    run_app()
