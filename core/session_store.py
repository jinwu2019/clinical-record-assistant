"""
SessionStore：本地 SQLite 存储住院会话、每日快照、已保存的文书。
────────────────────────────────────────────────────────
设计原则：
- 标准库 sqlite3，不引入额外依赖。
- 结构化字段（StructuredOrder/LabSnapshot）以 JSON 字符串列存。
- 默认路径：%APPDATA%\\MedicalAnalysis\\sessions.db（utils.db_loader.get_user_data_dir()）。
- WAL 模式，为未来后台任务留余量。
- 对外 API 只暴露稳定的 dataclass，不泄漏 sqlite row。
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from typing import Any, Dict, Iterable, List, Optional

from core.models import LabSnapshot, StructuredOrder
from core.patient_context import PatientContext
from core.session_models import AdmissionSession, DailySnapshot, now_iso
from utils.db_loader import get_user_data_dir


DEFAULT_DB_NAME = "sessions.db"


# ─────────────────────────────────────────
# DDL
# ─────────────────────────────────────────

_DDL = [
    """
    CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_name TEXT NOT NULL DEFAULT '',
        gender TEXT NOT NULL DEFAULT '',
        age TEXT NOT NULL DEFAULT '',
        medical_record_no TEXT NOT NULL DEFAULT '',
        admission_date TEXT NOT NULL DEFAULT '',
        discharge_date TEXT NOT NULL DEFAULT '',
        chief_complaint TEXT NOT NULL DEFAULT '',
        present_illness TEXT NOT NULL DEFAULT '',
        past_history TEXT NOT NULL DEFAULT '',
        diagnoses_json TEXT NOT NULL DEFAULT '[]',
        context_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS daily_snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL,
        date TEXT NOT NULL,
        orders_json TEXT NOT NULL DEFAULT '[]',
        labs_json TEXT,
        events TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL,
        UNIQUE(session_id, date),
        FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS session_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL,
        kind TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_snap_session_date ON daily_snapshots(session_id, date)",
    "CREATE INDEX IF NOT EXISTS idx_note_session ON session_notes(session_id, created_at)",
]


# ─────────────────────────────────────────
# Store
# ─────────────────────────────────────────

class SessionStore:
    """住院会话存储（SQLite）。线程不安全，每个 GUI 进程共用一个实例即可。"""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or os.path.join(get_user_data_dir(), DEFAULT_DB_NAME)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self._conn.cursor()
        for stmt in _DDL:
            cur.execute(stmt)
        self._ensure_columns(cur)
        self._conn.commit()

    def _ensure_columns(self, cur) -> None:
        rows = cur.execute("PRAGMA table_info(sessions)").fetchall()
        cols = {r["name"] for r in rows}
        if "context_json" not in cols:
            cur.execute("ALTER TABLE sessions ADD COLUMN context_json TEXT NOT NULL DEFAULT '{}'")

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass

    @contextmanager
    def _tx(self):
        cur = self._conn.cursor()
        try:
            yield cur
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    # ── sessions ──────────────────────────

    def create_session(self, session: AdmissionSession) -> int:
        ts = now_iso()
        session.created_at = session.created_at or ts
        session.updated_at = ts
        with self._tx() as cur:
            cur.execute(
                """
                INSERT INTO sessions
                    (patient_name, gender, age, medical_record_no,
                     admission_date, discharge_date,
                     chief_complaint, present_illness, past_history,
                     diagnoses_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session.patient_name, session.gender, session.age,
                    session.medical_record_no,
                    session.admission_date, session.discharge_date,
                    session.chief_complaint, session.present_illness,
                    session.past_history,
                    json.dumps(session.diagnoses or [], ensure_ascii=False),
                    session.created_at, session.updated_at,
                ),
            )
            session.id = cur.lastrowid
        return session.id

    def update_session(self, session: AdmissionSession) -> None:
        if session.id is None:
            raise ValueError("update_session requires session.id")
        session.updated_at = now_iso()
        with self._tx() as cur:
            cur.execute(
                """
                UPDATE sessions SET
                    patient_name=?, gender=?, age=?, medical_record_no=?,
                    admission_date=?, discharge_date=?,
                    chief_complaint=?, present_illness=?, past_history=?,
                    diagnoses_json=?, updated_at=?
                WHERE id=?
                """,
                (
                    session.patient_name, session.gender, session.age,
                    session.medical_record_no,
                    session.admission_date, session.discharge_date,
                    session.chief_complaint, session.present_illness,
                    session.past_history,
                    json.dumps(session.diagnoses or [], ensure_ascii=False),
                    session.updated_at, session.id,
                ),
            )

    def get_session(self, session_id: int) -> Optional[AdmissionSession]:
        row = self._conn.execute(
            "SELECT * FROM sessions WHERE id=?", (session_id,)
        ).fetchone()
        return _row_to_session(row) if row else None

    def list_sessions(self) -> List[AdmissionSession]:
        rows = self._conn.execute(
            "SELECT * FROM sessions ORDER BY COALESCE(admission_date, created_at) DESC, id DESC"
        ).fetchall()
        return [_row_to_session(r) for r in rows]

    def delete_session(self, session_id: int) -> None:
        with self._tx() as cur:
            cur.execute("DELETE FROM sessions WHERE id=?", (session_id,))

    # ── patient context ──────────────────

    def save_session_context(self, session_id: int, context: PatientContext) -> None:
        """Persist the integrated record-writing context for one admission."""
        ts = now_iso()
        with self._tx() as cur:
            cur.execute(
                "UPDATE sessions SET context_json=?, updated_at=? WHERE id=?",
                (json.dumps(context.to_dict(), ensure_ascii=False), ts, session_id),
            )

    def get_session_context(self, session_id: int) -> Optional[PatientContext]:
        row = self._conn.execute(
            "SELECT context_json FROM sessions WHERE id=?", (session_id,)
        ).fetchone()
        if not row:
            return None
        try:
            return PatientContext.from_dict(json.loads(row["context_json"] or "{}"))
        except Exception:
            return PatientContext()

    # ── daily snapshots ──────────────────

    def upsert_daily_snapshot(
        self,
        session_id: int,
        date: str,
        orders: Optional[Iterable[StructuredOrder]] = None,
        labs: Optional[LabSnapshot] = None,
        events: Optional[str] = None,
    ) -> None:
        """按 (session_id, date) 追加/覆盖当日快照。

        - orders / labs / events 任一为 None 表示"不修改此字段"。
        - orders 为空列表 / labs 为 None 的首次写入，会落成 [] / NULL。
        - 多次调用会**覆盖**（非累加），调用方决定要不要合并。
        """
        existing = self._get_daily_raw(session_id, date)
        orders_json = (
            json.dumps([o.to_dict() for o in orders], ensure_ascii=False)
            if orders is not None
            else (existing["orders_json"] if existing else "[]")
        )
        if labs is not None:
            labs_json = json.dumps(labs.to_dict(), ensure_ascii=False)
        else:
            labs_json = existing["labs_json"] if existing else None
        events_val = (
            events if events is not None
            else (existing["events"] if existing else "")
        )
        ts = now_iso()
        with self._tx() as cur:
            if existing:
                cur.execute(
                    """
                    UPDATE daily_snapshots
                    SET orders_json=?, labs_json=?, events=?, updated_at=?
                    WHERE session_id=? AND date=?
                    """,
                    (orders_json, labs_json, events_val, ts, session_id, date),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO daily_snapshots
                        (session_id, date, orders_json, labs_json, events, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (session_id, date, orders_json, labs_json, events_val, ts),
                )

    def get_daily_snapshot(self, session_id: int, date: str) -> Optional[DailySnapshot]:
        raw = self._get_daily_raw(session_id, date)
        return _raw_to_daily(raw) if raw else None

    def list_daily_snapshots(self, session_id: int) -> List[DailySnapshot]:
        rows = self._conn.execute(
            "SELECT * FROM daily_snapshots WHERE session_id=? ORDER BY date ASC",
            (session_id,),
        ).fetchall()
        return [_raw_to_daily(r) for r in rows]

    def _get_daily_raw(self, session_id: int, date: str) -> Optional[sqlite3.Row]:
        return self._conn.execute(
            "SELECT * FROM daily_snapshots WHERE session_id=? AND date=?",
            (session_id, date),
        ).fetchone()

    # ── saved notes ──────────────────────

    def save_note(self, session_id: int, kind: str, content: str) -> int:
        ts = now_iso()
        with self._tx() as cur:
            cur.execute(
                """
                INSERT INTO session_notes (session_id, kind, content, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, kind, content, ts),
            )
            return cur.lastrowid

    def list_notes(self, session_id: int, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        if kind:
            rows = self._conn.execute(
                "SELECT * FROM session_notes WHERE session_id=? AND kind=? ORDER BY created_at DESC",
                (session_id, kind),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM session_notes WHERE session_id=? ORDER BY created_at DESC",
                (session_id,),
            ).fetchall()
        return [
            {
                "id": r["id"], "session_id": r["session_id"],
                "kind": r["kind"], "content": r["content"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]


# ─────────────────────────────────────────
# Row helpers
# ─────────────────────────────────────────

def _row_to_session(row: sqlite3.Row) -> AdmissionSession:
    diagnoses = []
    try:
        diagnoses = json.loads(row["diagnoses_json"] or "[]")
    except Exception:
        diagnoses = []
    return AdmissionSession(
        id=row["id"],
        patient_name=row["patient_name"] or "",
        gender=row["gender"] or "",
        age=row["age"] or "",
        medical_record_no=row["medical_record_no"] or "",
        admission_date=row["admission_date"] or "",
        discharge_date=row["discharge_date"] or "",
        chief_complaint=row["chief_complaint"] or "",
        present_illness=row["present_illness"] or "",
        past_history=row["past_history"] or "",
        diagnoses=diagnoses,
        created_at=row["created_at"] or "",
        updated_at=row["updated_at"] or "",
    )


def _raw_to_daily(row: sqlite3.Row) -> DailySnapshot:
    orders: List[StructuredOrder] = []
    try:
        raw_orders = json.loads(row["orders_json"] or "[]")
        orders = [StructuredOrder.from_dict(d) for d in raw_orders]
    except Exception:
        orders = []
    labs: Optional[LabSnapshot] = None
    if row["labs_json"]:
        try:
            labs = LabSnapshot.from_dict(json.loads(row["labs_json"]))
        except Exception:
            labs = None
    return DailySnapshot(
        session_id=row["session_id"],
        date=row["date"],
        orders=orders,
        labs=labs,
        events=row["events"] or "",
        updated_at=row["updated_at"] or "",
    )
