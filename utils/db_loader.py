"""Local CSV database loader.

The older implementation used pandas only for very small CSV lookups.  Keeping a
tiny pandas-like adapter here preserves the legacy analyzer interfaces while
avoiding heavy runtime dependencies in the offline EXE.
"""

from __future__ import annotations

import csv
import os
import sys


class SimpleTable:
    """Small subset of DataFrame behavior used by the legacy analyzers."""

    def __init__(self, rows=None, columns=None):
        self._rows = rows or []
        self.columns = columns or []

    @property
    def empty(self):
        return not self._rows

    def iterrows(self):
        for index, row in enumerate(self._rows):
            yield index, row

    def rename(self, columns=None):
        columns = columns or {}
        new_columns = [columns.get(col, col) for col in self.columns]
        new_rows = []
        for row in self._rows:
            new_rows.append({columns.get(key, key): value for key, value in row.items()})
        return SimpleTable(new_rows, new_columns)

    def copy(self):
        return SimpleTable([row.copy() for row in self._rows], list(self.columns))


def get_data_dir():
    """Return bundled data directory for source or PyInstaller runtime."""
    if getattr(sys, "frozen", False):
        return os.path.join(sys._MEIPASS, "data")

    utils_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(utils_dir)
    release_data_dir = os.path.join(project_root, "Release", "data")
    if os.path.isdir(release_data_dir):
        return release_data_dir
    return os.path.join(project_root, "data")


def load_csv(filename):
    """Load a local CSV file with common Chinese encodings."""
    path = os.path.join(get_data_dir(), filename)
    if not os.path.exists(path):
        return SimpleTable()

    for encoding in ("utf-8-sig", "utf-8", "gbk", "gb2312"):
        try:
            with open(path, "r", encoding=encoding, newline="") as handle:
                sample = handle.read(4096)
                handle.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
                except csv.Error:
                    dialect = csv.excel
                reader = csv.DictReader(handle, dialect=dialect)
                columns = [col or "" for col in (reader.fieldnames or [])]
                rows = [
                    {key or "": value or "" for key, value in row.items()}
                    for row in reader
                ]
                return SimpleTable(rows, columns)
        except UnicodeDecodeError:
            continue
        except Exception:
            return SimpleTable()
    return SimpleTable()


def get_tcm_effect_df():
    return load_csv("中药功效数据库.csv")


def get_tcm_ext_df():
    return load_csv("中药扩展数据库_含炮制品.csv")


def get_tcm_formula_df():
    return load_csv("经典方剂数据库.csv")


def get_lab_reference_df():
    return load_csv("检验项目参考值数据库.csv")


def get_medication_df():
    return load_csv("药物数据库.csv")


def get_user_data_dir():
    """Writable runtime directory for SQLite session data."""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    target = (
        os.path.join(base, "MedicalAnalysis")
        if os.environ.get("APPDATA")
        else os.path.join(base, ".medical_analysis")
    )
    try:
        os.makedirs(target, exist_ok=True)
    except Exception:
        pass
    return target
