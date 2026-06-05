"""TXT and Word export helpers."""
from __future__ import annotations

import os


def export_text_to_txt(path: str, text: str) -> str:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text or "")
    return path


def export_text_to_docx(path: str, text: str, title: str = "") -> str:
    try:
        from docx import Document
    except Exception as e:
        raise RuntimeError("python-docx 不可用，无法导出 Word：{0}".format(e))
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    doc = Document()
    if title:
        doc.add_heading(title, level=1)
    for para in (text or "").splitlines():
        if para.strip():
            doc.add_paragraph(para)
        else:
            doc.add_paragraph("")
    doc.save(path)
    return path

