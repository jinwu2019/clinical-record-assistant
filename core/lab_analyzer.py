"""
检验分析模块 - Lab Analyzer
按系统分组分析，联合判断，避免过度分析
兼容Python 3.8 / Win7
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

# ─────────────────────────────────────────
# 1. 规范化参考值数据库（内嵌，不依赖CSV）
# ─────────────────────────────────────────
# 格式: canonical_name -> {low, high, crit_low, crit_high, unit, group}
CANON_REF = {
    # ── 肾功能 ──
    "肌酐":     {"low": 44,    "high": 106,   "crit_low": None, "crit_high": 707,   "unit": "μmol/L",  "group": "肾功能"},
    "尿素":     {"low": 2.9,   "high": 7.5,   "crit_low": None, "crit_high": 30,    "unit": "mmol/L",  "group": "肾功能"},
    "尿酸":     {"low": 150,   "high": 420,   "crit_low": None, "crit_high": 800,   "unit": "μmol/L",  "group": "肾功能"},

    # ── 电解质 ──
    "钾":       {"low": 3.5,   "high": 5.5,   "crit_low": 2.5,  "crit_high": 6.5,   "unit": "mmol/L",  "group": "电解质"},
    "钠":       {"low": 135,   "high": 145,   "crit_low": 120,  "crit_high": 160,   "unit": "mmol/L",  "group": "电解质"},
    "氯":       {"low": 98,    "high": 107,   "crit_low": 80,   "crit_high": 120,   "unit": "mmol/L",  "group": "电解质"},
    "钙":       {"low": 2.1,   "high": 2.6,   "crit_low": 1.6,  "crit_high": 3.5,   "unit": "mmol/L",  "group": "电解质"},
    "镁":       {"low": 0.7,   "high": 1.1,   "crit_low": 0.4,  "crit_high": 2.0,   "unit": "mmol/L",  "group": "电解质"},
    "磷":       {"low": 0.8,   "high": 1.6,   "crit_low": 0.5,  "crit_high": 2.5,   "unit": "mmol/L",  "group": "电解质"},
    "碳酸氢根": {"low": 22,    "high": 29,    "crit_low": 15,   "crit_high": 40,    "unit": "mmol/L",  "group": "电解质"},

    # ── 血常规 ──
    "血红蛋白":     {"low": 110,  "high": 160,  "crit_low": 60,   "crit_high": 200,  "unit": "g/L",      "group": "血常规"},
    "白细胞计数":   {"low": 3.5,  "high": 9.5,  "crit_low": 1.0,  "crit_high": 30,   "unit": "×10⁹/L",  "group": "血常规"},
    "血小板计数":   {"low": 125,  "high": 350,  "crit_low": 30,   "crit_high": 1000, "unit": "×10⁹/L",  "group": "血常规"},
    "中性粒细胞绝对值": {"low": 1.8, "high": 6.3, "crit_low": 0.5, "crit_high": None, "unit": "×10⁹/L", "group": "血常规"},
    "中性粒细胞百分比": {"low": 50, "high": 70, "crit_low": None, "crit_high": None, "unit": "%",       "group": "血常规"},
    "淋巴细胞百分比":   {"low": 20, "high": 40, "crit_low": None, "crit_high": None, "unit": "%",       "group": "血常规"},
    "红细胞计数":   {"low": 3.8,  "high": 5.5,  "crit_low": 2.0,  "crit_high": None, "unit": "×10¹²/L","group": "血常规"},

    # ── 肝功能 ──
    "丙氨酸氨基转移酶":     {"low": 0,   "high": 40,  "crit_low": None, "crit_high": 500,  "unit": "U/L",    "group": "肝功能"},
    "天门冬氨酸氨基转移酶": {"low": 0,   "high": 40,  "crit_low": None, "crit_high": 500,  "unit": "U/L",    "group": "肝功能"},
    "碱性磷酸酶":           {"low": 40,  "high": 150, "crit_low": None, "crit_high": 1000, "unit": "U/L",    "group": "肝功能"},
    "谷氨酰转肽酶":         {"low": 10,  "high": 60,  "crit_low": None, "crit_high": 1000, "unit": "U/L",    "group": "肝功能"},
    "总胆红素":             {"low": 5.1, "high": 28,  "crit_low": None, "crit_high": 100,  "unit": "μmol/L", "group": "肝功能"},
    "直接胆红素":           {"low": 0,   "high": 10,  "crit_low": None, "crit_high": 60,   "unit": "μmol/L", "group": "肝功能"},
    "白蛋白":               {"low": 35,  "high": 55,  "crit_low": 25,   "crit_high": None, "unit": "g/L",    "group": "肝功能"},
    "总蛋白":               {"low": 60,  "high": 80,  "crit_low": None, "crit_high": None, "unit": "g/L",    "group": "肝功能"},

    # ── 心肌标志物 ──
    "肌钙蛋白I":         {"low": 0,   "high": 0.04, "crit_low": None, "crit_high": 1.0,   "unit": "ng/mL", "group": "心肌标志物"},
    "肌钙蛋白T":         {"low": 0,   "high": 0.01, "crit_low": None, "crit_high": 1.0,   "unit": "ng/mL", "group": "心肌标志物"},
    "肌酸激酶同工酶":    {"low": 0,   "high": 25,   "crit_low": None, "crit_high": 200,   "unit": "U/L",   "group": "心肌标志物"},
    "肌酸激酶":          {"low": 24,  "high": 200,  "crit_low": None, "crit_high": 2000,  "unit": "U/L",   "group": "心肌标志物"},
    "乳酸脱氢酶":        {"low": 120, "high": 250,  "crit_low": None, "crit_high": 1000,  "unit": "U/L",   "group": "心肌标志物"},
    "B型利钠肽":         {"low": 0,   "high": 100,  "crit_low": None, "crit_high": 5000,  "unit": "pg/mL", "group": "心肌标志物"},
    "NT-proBNP":         {"low": 0,   "high": 125,  "crit_low": None, "crit_high": 35000, "unit": "pg/mL", "group": "心肌标志物"},

    # ── 炎症指标 ──
    "C反应蛋白":       {"low": 0, "high": 10,  "crit_low": None, "crit_high": 200, "unit": "mg/L",  "group": "炎症指标"},
    "降钙素原":        {"low": 0, "high": 0.5, "crit_low": None, "crit_high": 10,  "unit": "ng/mL", "group": "炎症指标"},
    "血清淀粉样蛋白A": {"low": 0, "high": 10,  "crit_low": None, "crit_high": 100, "unit": "mg/L",  "group": "炎症指标"},
    "红细胞沉降率":    {"low": 0, "high": 20,  "crit_low": None, "crit_high": None,"unit": "mm/h",  "group": "炎症指标"},

    # ── 凝血功能 ──
    "凝血酶原时间":         {"low": 11,  "high": 14.5, "crit_low": None, "crit_high": 40,  "unit": "s",       "group": "凝血功能"},
    "活化部分凝血活酶时间": {"low": 28,  "high": 40,   "crit_low": None, "crit_high": 100, "unit": "s",       "group": "凝血功能"},
    "国际标准化比值":       {"low": 0.9, "high": 1.2,  "crit_low": None, "crit_high": 5,   "unit": "",        "group": "凝血功能"},
    "纤维蛋白原":           {"low": 2.0, "high": 4.0,  "crit_low": 1.0,  "crit_high": 6.0, "unit": "g/L",     "group": "凝血功能"},
    "D-二聚体":             {"low": 0,   "high": 0.5,  "crit_low": None, "crit_high": 5,   "unit": "mg/L FEU","group": "凝血功能"},

    # ── 血脂 ──
    "总胆固醇":       {"low": 0, "high": 5.2,  "crit_low": None, "crit_high": None, "unit": "mmol/L", "group": "血脂"},
    "甘油三酯":       {"low": 0, "high": 1.7,  "crit_low": None, "crit_high": 11.3, "unit": "mmol/L", "group": "血脂"},
    "低密度脂蛋白胆固醇": {"low": 0, "high": 3.37, "crit_low": None, "crit_high": None, "unit": "mmol/L", "group": "血脂"},
    "高密度脂蛋白胆固醇": {"low": 1.0, "high": 99, "crit_low": None, "crit_high": None, "unit": "mmol/L", "group": "血脂"},

    # ── 血糖 ──
    "血糖":       {"low": 3.9, "high": 6.1,  "crit_low": 2.5,  "crit_high": 33.3, "unit": "mmol/L", "group": "血糖"},
    "糖化血红蛋白": {"low": 4.0, "high": 6.0, "crit_low": None, "crit_high": None,  "unit": "%",      "group": "血糖"},

    # ── 其他 ──
    "乳酸": {"low": 0.5, "high": 2.0, "crit_low": None, "crit_high": 5.0, "unit": "mmol/L", "group": "其他"},
    "淀粉酶": {"low": 28, "high": 100, "crit_low": None, "crit_high": 1000, "unit": "U/L", "group": "其他"},
    "脂肪酶": {"low": 13, "high": 60, "crit_low": None, "crit_high": 1000, "unit": "U/L", "group": "其他"},
}

# ─────────────────────────────────────────
# 2. 别名映射（各种写法 -> 规范名）
# ─────────────────────────────────────────
ALIAS_MAP = {
    # 肌酐
    "肌酐": "肌酐", "cr": "肌酐", "crea": "肌酐", "血肌酐": "肌酐",
    "creatinine": "肌酐", "肌酸酐": "肌酐",
    # 尿素
    "尿素": "尿素", "bun": "尿素", "尿素氮": "尿素", "血尿素": "尿素",
    "尿素氮(bun)": "尿素", "血尿素氮": "尿素",
    # 尿酸
    "尿酸": "尿酸", "ua": "尿酸", "血尿酸": "尿酸",
    # 钾
    "钾": "钾", "k": "钾", "k+": "钾", "血钾": "钾", "钾离子": "钾",
    # 钠
    "钠": "钠", "na": "钠", "na+": "钠", "血钠": "钠", "钠离子": "钠",
    # 氯
    "氯": "氯", "cl": "氯", "cl-": "氯", "血氯": "氯",
    # 钙
    "钙": "钙", "ca": "钙", "ca2+": "钙", "血钙": "钙",
    # 镁
    "镁": "镁", "mg": "镁", "mg2+": "镁", "血镁": "镁",
    # 磷
    "磷": "磷", "p": "磷", "血磷": "磷", "无机磷": "磷",
    # 碳酸氢根
    "碳酸氢根": "碳酸氢根", "hco3": "碳酸氢根", "hco3-": "碳酸氢根",
    "二氧化碳": "碳酸氢根", "co2": "碳酸氢根", "碳酸氢盐": "碳酸氢根",
    "碳酸氢": "碳酸氢根", "二氧化碳结合力": "碳酸氢根",
    # 血红蛋白
    "血红蛋白": "血红蛋白", "hgb": "血红蛋白", "hb": "血红蛋白",
    "hemoglobin": "血红蛋白", "血色素": "血红蛋白",
    # 白细胞计数
    "白细胞计数": "白细胞计数", "wbc": "白细胞计数", "白细胞": "白细胞计数",
    "leukocyte": "白细胞计数",
    # 血小板计数
    "血小板计数": "血小板计数", "plt": "血小板计数", "血小板": "血小板计数",
    "platelet": "血小板计数",
    # 中性粒细胞百分比
    "中性粒细胞绝对值": "中性粒细胞绝对值", "中性粒细胞": "中性粒细胞绝对值",
    "neut#": "中性粒细胞绝对值", "ne#": "中性粒细胞绝对值", "neu#": "中性粒细胞绝对值",
    "中性粒细胞百分比": "中性粒细胞百分比", "neu%": "中性粒细胞百分比",
    "ne%": "中性粒细胞百分比", "neut%": "中性粒细胞百分比",
    "中性粒细胞%": "中性粒细胞百分比", "中性比例": "中性粒细胞百分比",
    # 淋巴细胞百分比
    "淋巴细胞百分比": "淋巴细胞百分比", "lym%": "淋巴细胞百分比",
    "ly%": "淋巴细胞百分比", "lymph%": "淋巴细胞百分比",
    # 红细胞计数
    "红细胞计数": "红细胞计数", "rbc": "红细胞计数", "红细胞": "红细胞计数",
    # ALT
    "丙氨酸氨基转移酶": "丙氨酸氨基转移酶", "alt": "丙氨酸氨基转移酶",
    "谷丙转氨酶": "丙氨酸氨基转移酶", "gpt": "丙氨酸氨基转移酶",
    "丙氨酸转氨酶": "丙氨酸氨基转移酶",
    # AST
    "天门冬氨酸氨基转移酶": "天门冬氨酸氨基转移酶", "ast": "天门冬氨酸氨基转移酶",
    "谷草转氨酶": "天门冬氨酸氨基转移酶", "got": "天门冬氨酸氨基转移酶",
    "天冬氨酸转氨酶": "天门冬氨酸氨基转移酶",
    # ALP
    "碱性磷酸酶": "碱性磷酸酶", "alp": "碱性磷酸酶", "碱磷酶": "碱性磷酸酶",
    # GGT
    "谷氨酰转肽酶": "谷氨酰转肽酶", "ggt": "谷氨酰转肽酶",
    "γ-gt": "谷氨酰转肽酶", "r-gt": "谷氨酰转肽酶", "γgt": "谷氨酰转肽酶",
    # 总胆红素
    "总胆红素": "总胆红素", "tbil": "总胆红素", "胆红素": "总胆红素",
    "总胆": "总胆红素",
    # 直接胆红素
    "直接胆红素": "直接胆红素", "dbil": "直接胆红素", "结合胆红素": "直接胆红素",
    # 白蛋白
    "白蛋白": "白蛋白", "alb": "白蛋白",
    # 总蛋白
    "总蛋白": "总蛋白", "tp": "总蛋白", "全蛋白": "总蛋白",
    # 肌钙蛋白I
    "肌钙蛋白i": "肌钙蛋白I", "ctni": "肌钙蛋白I", "tni": "肌钙蛋白I",
    "肌钙蛋白": "肌钙蛋白I", "高敏肌钙蛋白i": "肌钙蛋白I",
    # 肌钙蛋白T
    "肌钙蛋白t": "肌钙蛋白T", "ctnt": "肌钙蛋白T", "tnt": "肌钙蛋白T",
    # CK-MB
    "肌酸激酶同工酶": "肌酸激酶同工酶", "ck-mb": "肌酸激酶同工酶",
    "ckmb": "肌酸激酶同工酶",
    # CK
    "肌酸激酶": "肌酸激酶", "ck": "肌酸激酶", "cpk": "肌酸激酶",
    # LDH
    "乳酸脱氢酶": "乳酸脱氢酶", "ldh": "乳酸脱氢酶", "乳脱": "乳酸脱氢酶",
    # BNP
    "b型利钠肽": "B型利钠肽", "bnp": "B型利钠肽", "脑钠肽": "B型利钠肽",
    # NT-proBNP
    "nt-probnp": "NT-proBNP", "ntprobnp": "NT-proBNP", "pro-bnp": "NT-proBNP",
    # CRP
    "c反应蛋白": "C反应蛋白", "crp": "C反应蛋白",
    "超敏crp": "C反应蛋白", "hscrp": "C反应蛋白", "hs-crp": "C反应蛋白",
    # PCT
    "降钙素原": "降钙素原", "pct": "降钙素原",
    # SAA
    "血清淀粉样蛋白a": "血清淀粉样蛋白A", "saa": "血清淀粉样蛋白A",
    # ESR
    "红细胞沉降率": "红细胞沉降率", "esr": "红细胞沉降率", "血沉": "红细胞沉降率",
    # PT
    "凝血酶原时间": "凝血酶原时间", "pt": "凝血酶原时间",
    # APTT
    "活化部分凝血活酶时间": "活化部分凝血活酶时间", "aptt": "活化部分凝血活酶时间",
    "apt": "活化部分凝血活酶时间",
    # INR
    "国际标准化比值": "国际标准化比值", "inr": "国际标准化比值",
    # FIB
    "纤维蛋白原": "纤维蛋白原", "fib": "纤维蛋白原", "fbg": "纤维蛋白原",
    # D-二聚体
    "d-二聚体": "D-二聚体", "d二聚体": "D-二聚体", "d-dimer": "D-二聚体",
    # 血糖
    "血糖": "血糖", "glu": "血糖", "glucose": "血糖", "空腹血糖": "血糖",
    # 糖化血红蛋白
    "糖化血红蛋白": "糖化血红蛋白", "hba1c": "糖化血红蛋白", "ghb": "糖化血红蛋白",
    # 血脂
    "总胆固醇": "总胆固醇", "tc": "总胆固醇", "chol": "总胆固醇",
    "甘油三酯": "甘油三酯", "tg": "甘油三酯", "triglyceride": "甘油三酯",
    "低密度脂蛋白胆固醇": "低密度脂蛋白胆固醇", "ldl-c": "低密度脂蛋白胆固醇",
    "ldl": "低密度脂蛋白胆固醇",
    "高密度脂蛋白胆固醇": "高密度脂蛋白胆固醇", "hdl-c": "高密度脂蛋白胆固醇",
    "hdl": "高密度脂蛋白胆固醇",
    # 乳酸
    "乳酸": "乳酸", "lac": "乳酸", "lactic": "乳酸",
    # 淀粉酶
    "淀粉酶": "淀粉酶", "amy": "淀粉酶", "amylase": "淀粉酶",
    # 脂肪酶
    "脂肪酶": "脂肪酶", "lipa": "脂肪酶", "lipase": "脂肪酶",
}

# ─────────────────────────────────────────
# 3. 检验文本解析
# ─────────────────────────────────────────
_LAB_ITEM_RE = re.compile(
    r"^\s*(?P<name>[\u4e00-\u9fa5A-Za-z0-9\+\-\s/%\(\)\.]+?)\s*"
    r"[:：]?\s*(?P<val>-?\d+(?:\.\d+)?)\s*"
    r"(?P<unit>[A-Za-zμµΜ/·%xX^0-9\-]+)?\s*"
    r"(?P<flag>[↑↓HLhlTFtf]*)\s*$",
    re.U,
)
_SPLIT_RE = re.compile(r"[，,\n;；]+")


def _parse_lab_text(text):
    """解析检验文本，返回 [(name, value, unit), ...]"""
    if not text:
        return []
    # OCR修正
    t = text.replace("\u00A0", " ").replace("\u3000", " ")
    t = t.replace("×", "x").replace("八L", "/L")
    t = re.sub(r"20\d{2}[/\-]\d{1,2}[/\-]\d{1,2}[^：:]{0,50}[:：]", "", t)
    t = re.sub(r"[;；]", ",", t)
    t = t.replace("\n", ",")

    results = []
    for tok in _SPLIT_RE.split(t):
        tok = tok.strip()
        if not tok:
            continue
        m = _LAB_ITEM_RE.match(tok)
        if not m:
            continue
        name = m.group("name").strip().rstrip(".:：")
        try:
            value = float(m.group("val"))
        except Exception:
            continue
        # 只去掉箭头符号；H/L 可能是单位的一部分（如 μmol/L、g/L）
        unit = re.sub(r"[↑↓]", "", (m.group("unit") or "")).strip()
        results.append((name, value, unit))
    return results


def _resolve_name(raw_name):
    """将各种写法的检验名解析为规范名"""
    key = raw_name.strip().lower()
    # 直接查
    canon = ALIAS_MAP.get(key)
    if canon:
        return canon
    # 去掉括号内容再查
    key2 = re.sub(r"[\(（][^\)）]*[\)）]", "", key).strip()
    canon = ALIAS_MAP.get(key2)
    if canon:
        return canon
    # 部分包含匹配
    for alias, canon in ALIAS_MAP.items():
        if alias and (alias in key or key in alias) and len(alias) >= 2:
            return canon
    return None


def _get_status(value, ref):
    """判断状态：critical / high / low / normal"""
    low, high = ref.get("low"), ref.get("high")
    crit_low, crit_high = ref.get("crit_low"), ref.get("crit_high")
    if crit_high is not None and value >= crit_high:
        return "critical"
    if crit_low is not None and value <= crit_low:
        return "critical"
    if high is not None and value > high:
        return "high"
    if low is not None and value < low:
        return "low"
    return "normal"


def _deviation_ratio(value, ref, status):
    """计算偏离比例（相对于正常上限或下限）"""
    if status == "critical":
        return 2.0
    high = ref.get("high")
    low = ref.get("low")
    if status == "high" and high and high > 0:
        return value / high
    if status == "low" and low and low > 0:
        return low / value if value > 0 else 2.0
    return 1.0


# ─────────────────────────────────────────
# 4. 临床解读规则
# ─────────────────────────────────────────

def _fmt_val(name, value, unit, status):
    """格式化单个指标描述"""
    u = unit or CANON_REF.get(name, {}).get("unit", "")
    if status == "critical":
        return "{0}{1}{2}（危急值）".format(name, value, u)
    if status == "high":
        return "{0}{1}{2}升高".format(name, value, u)
    if status == "low":
        return "{0}{1}{2}降低".format(name, value, u)
    return ""


def _interpret_renal(items):
    """肾功能组解读"""
    cr = items.get("肌酐")
    bun = items.get("尿素")
    ua = items.get("尿酸")
    findings = []
    diagnosis = []
    suggestions = []

    if cr:
        v = cr["value"]
        s = cr["status"]
        findings.append(_fmt_val("肌酐", v, cr["unit"], s))
        if v >= 707 or s == "critical":
            diagnosis.append("急性肾损伤（危重）")
            suggestions.append("立即评估肾替代治疗指征，急查血气分析")
        elif v > 353:
            diagnosis.append("急性/慢性肾功能不全（重度）")
            suggestions.append("紧急肾内科会诊，限制钾磷摄入")
        elif v > 200:
            diagnosis.append("肾功能中度损伤")
            suggestions.append("密切监测肾功能，控制容量")
        elif v > 106:
            diagnosis.append("肾功能轻度受损")

    if bun:
        v = bun["value"]
        s = bun["status"]
        if s != "normal":
            findings.append(_fmt_val("尿素氮", v, bun["unit"], s))
            if "肾功能" not in " ".join(diagnosis):
                diagnosis.append("肾功能异常")

    if ua:
        v = ua["value"]
        s = ua["status"]
        if s != "normal" and ua["deviation"] > 1.5:
            findings.append(_fmt_val("尿酸", v, ua["unit"], s))
            if s == "high":
                diagnosis.append("高尿酸血症")

    return findings, diagnosis, suggestions


def _interpret_electrolyte(items):
    """电解质组解读"""
    k = items.get("钾")
    na = items.get("钠")
    cl = items.get("氯")
    hco3 = items.get("碳酸氢根")
    ca = items.get("钙")
    mg = items.get("镁")
    p = items.get("磷")

    findings = []
    diagnosis = []
    suggestions = []

    if k:
        v = k["value"]
        s = k["status"]
        if s != "normal":
            findings.append(_fmt_val("钾", v, k["unit"], s))
            if v >= 6.5 or s == "critical":
                diagnosis.append("高钾血症（危及生命）")
                suggestions.append("急查心电图（高钾心律失常风险），葡萄糖酸钙保护心肌，纠正高钾")
            elif v > 5.5:
                diagnosis.append("高钾血症")
                suggestions.append("限钾饮食，监测心电图")
            elif v < 2.5 or s == "critical":
                diagnosis.append("低钾血症（危急）")
                suggestions.append("紧急补钾，监测心电图")
            elif v < 3.5:
                diagnosis.append("低钾血症")
                suggestions.append("补钾治疗")

    if hco3:
        v = hco3["value"]
        s = hco3["status"]
        if s != "normal":
            findings.append(_fmt_val("碳酸氢根", v, hco3["unit"], s))
            if v < 15:
                diagnosis.append("代谢性酸中毒（重度）")
                suggestions.append("急查血气分析，评估酸中毒原因")
            elif v < 22:
                diagnosis.append("代谢性酸中毒")
            elif v > 29:
                diagnosis.append("代谢性碱中毒")

    if na:
        v = na["value"]
        s = na["status"]
        if s != "normal" and na["deviation"] > 1.1:
            findings.append(_fmt_val("钠", v, na["unit"], s))
            if v < 120 or s == "critical":
                diagnosis.append("严重低钠血症")
                suggestions.append("紧急纠正低钠，警惕脑水肿")
            elif v < 135:
                diagnosis.append("低钠血症")
            elif v > 160 or s == "critical":
                diagnosis.append("严重高钠血症")
            elif v > 145:
                diagnosis.append("高钠血症")

    if ca:
        v = ca["value"]
        s = ca["status"]
        if s != "normal":
            findings.append(_fmt_val("钙", v, ca["unit"], s))
            if s == "critical":
                diagnosis.append("严重钙代谢异常")
                suggestions.append("急查甲状旁腺功能，心电监护")
            elif s == "low":
                diagnosis.append("低钙血症")
            elif s == "high":
                diagnosis.append("高钙血症")

    if mg and mg["status"] != "normal":
        findings.append(_fmt_val("镁", mg["value"], mg["unit"], mg["status"]))
        diagnosis.append("镁代谢异常")

    if p and p["status"] != "normal" and p["deviation"] > 1.3:
        findings.append(_fmt_val("磷", p["value"], p["unit"], p["status"]))
        diagnosis.append("磷代谢异常")

    return findings, diagnosis, suggestions


def _interpret_blood_routine(items):
    """血常规组解读"""
    hgb = items.get("血红蛋白")
    wbc = items.get("白细胞计数")
    plt = items.get("血小板计数")
    neu = items.get("中性粒细胞百分比")

    findings = []
    diagnosis = []
    suggestions = []

    if hgb:
        v = hgb["value"]
        s = hgb["status"]
        if s != "normal":
            findings.append(_fmt_val("血红蛋白", v, hgb["unit"], s))
            if v < 60 or s == "critical":
                diagnosis.append("重度贫血")
                suggestions.append("急查血型及交叉配血，评估输血指征")
            elif v < 90:
                diagnosis.append("中度贫血")
                suggestions.append("完善贫血病因检查（铁蛋白、叶酸、维生素B12）")
            elif v < 110:
                diagnosis.append("轻度贫血")

    if wbc:
        v = wbc["value"]
        s = wbc["status"]
        if s != "normal" and wbc["deviation"] > 1.3:
            findings.append(_fmt_val("白细胞计数", v, wbc["unit"], s))
            if v < 1.0 or s == "critical":
                diagnosis.append("粒细胞缺乏症")
                suggestions.append("保护性隔离，感染科急会诊")
            elif v < 3.5:
                diagnosis.append("白细胞减少")
            elif v > 30 or s == "critical":
                diagnosis.append("白细胞显著升高（感染或血液系统疾病）")
                suggestions.append("血培养，完善骨髓检查排查血液病")
            elif v > 9.5:
                if neu and neu["value"] > 70:
                    diagnosis.append("白细胞升高（中性粒细胞为主，提示感染）")
                else:
                    diagnosis.append("白细胞升高")

    if plt:
        v = plt["value"]
        s = plt["status"]
        if s != "normal" and plt["deviation"] > 1.3:
            findings.append(_fmt_val("血小板计数", v, plt["unit"], s))
            if v < 30 or s == "critical":
                diagnosis.append("严重血小板减少（出血风险极高）")
                suggestions.append("评估出血风险，血小板输注指征，排查DIC")
            elif v < 80:
                diagnosis.append("血小板减少")
                suggestions.append("监测出血倾向，完善凝血检查")
            elif v < 125:
                diagnosis.append("血小板轻度减少")

    return findings, diagnosis, suggestions


def _interpret_liver(items):
    """肝功能组解读"""
    alt = items.get("丙氨酸氨基转移酶")
    ast = items.get("天门冬氨酸氨基转移酶")
    alp = items.get("碱性磷酸酶")
    ggt = items.get("谷氨酰转肽酶")
    tbil = items.get("总胆红素")
    dbil = items.get("直接胆红素")
    alb = items.get("白蛋白")
    tp = items.get("总蛋白")

    findings = []
    diagnosis = []
    suggestions = []

    # 判断肝损伤模式
    hepatocellular = (alt and alt["value"] > 40) or (ast and ast["value"] > 40)
    cholestatic = (alp and alp["value"] > 150) and (ggt and ggt["value"] > 60)

    if alt and alt["status"] != "normal":
        findings.append(_fmt_val("ALT", alt["value"], alt["unit"], alt["status"]))
        if alt["value"] >= 500:
            diagnosis.append("急性肝损伤（ALT重度升高）")
            suggestions.append("急查乙肝丙肝标志物，停用肝毒性药物，保肝治疗")
        elif alt["value"] > 200:
            diagnosis.append("肝损伤（ALT明显升高）")
            suggestions.append("保肝治疗，监测肝功能")
        elif alt["value"] > 80:
            diagnosis.append("肝损伤（ALT中度升高）")

    if ast and ast["status"] != "normal":
        findings.append(_fmt_val("AST", ast["value"], ast["unit"], ast["status"]))
        # AST/ALT比值判断
        if alt and alt["value"] > 0:
            ratio = ast["value"] / alt["value"]
            if ratio > 2 and ast["value"] > 80:
                if "心肌" not in " ".join(diagnosis):
                    diagnosis.append("AST/ALT比值>2（需排除心肌损伤或酒精性肝病）")

    if cholestatic:
        if alp:
            findings.append(_fmt_val("ALP", alp["value"], alp["unit"], alp["status"]))
        if ggt:
            findings.append(_fmt_val("GGT", ggt["value"], ggt["unit"], ggt["status"]))
        diagnosis.append("胆汁淤积型肝损伤")
        suggestions.append("腹部超声检查排查梗阻性黄疸，完善ERCP评估")
    elif alp and alp["status"] == "high" and alp["deviation"] > 1.3:
        findings.append(_fmt_val("ALP", alp["value"], alp["unit"], alp["status"]))
    if ggt and not cholestatic and ggt["status"] == "high" and ggt["deviation"] > 1.5:
        findings.append(_fmt_val("GGT", ggt["value"], ggt["unit"], ggt["status"]))

    if tbil and tbil["status"] != "normal":
        findings.append(_fmt_val("总胆红素", tbil["value"], tbil["unit"], tbil["status"]))
        if tbil["value"] > 100:
            diagnosis.append("重度黄疸")
            suggestions.append("急查病因，评估人工肝支持治疗指征")
        elif tbil["value"] > 28:
            diagnosis.append("黄疸")
        if dbil and dbil["value"] > 0 and tbil["value"] > 0:
            direct_ratio = dbil["value"] / tbil["value"]
            if direct_ratio > 0.5:
                diagnosis.append("直接胆红素为主（梗阻性/肝细胞性黄疸）")

    if alb and alb["status"] == "low":
        findings.append(_fmt_val("白蛋白", alb["value"], alb["unit"], alb["status"]))
        if alb["value"] < 25 or alb["status"] == "critical":
            diagnosis.append("低白蛋白血症（重度，肝脏合成功能下降）")
            suggestions.append("白蛋白输注，评估肝硬化失代偿")
        else:
            diagnosis.append("低白蛋白血症")

    return findings, diagnosis, suggestions


def _interpret_cardiac(items):
    """心肌标志物组解读"""
    tni = items.get("肌钙蛋白I")
    ckmb = items.get("肌酸激酶同工酶")
    ck = items.get("肌酸激酶")
    ldh = items.get("乳酸脱氢酶")
    bnp = items.get("B型利钠肽")
    ntprobnp = items.get("NT-proBNP")

    findings = []
    diagnosis = []
    suggestions = []

    if tni and tni["status"] != "normal":
        findings.append(_fmt_val("肌钙蛋白I", tni["value"], tni["unit"], tni["status"]))
        if tni["value"] >= 1.0 or tni["status"] == "critical":
            diagnosis.append("心肌严重损伤（需排除急性心肌梗死）")
            suggestions.append("立即心电图，心内科急会诊，急诊PCI评估")
        elif tni["value"] > 0.04:
            diagnosis.append("心肌损伤标志物升高（需排除ACS）")
            suggestions.append("心电图动态监测，排查ACS")

    if ckmb and ckmb["status"] != "normal" and ckmb["deviation"] > 1.5:
        findings.append(_fmt_val("CK-MB", ckmb["value"], ckmb["unit"], ckmb["status"]))
        if "心肌" not in " ".join(diagnosis):
            diagnosis.append("心肌损伤")

    if ck and ck["status"] != "normal" and ck["deviation"] > 1.5:
        findings.append(_fmt_val("肌酸激酶", ck["value"], ck["unit"], ck["status"]))
        if ck["value"] > 1000:
            diagnosis.append("肌酸激酶重度升高（横纹肌溶解/急性心肌梗死？）")
            suggestions.append("急查尿色，肌红蛋白，保护肾功能")

    if bnp and bnp["status"] != "normal":
        findings.append(_fmt_val("BNP", bnp["value"], bnp["unit"], bnp["status"]))
        if bnp["value"] > 400:
            diagnosis.append("心力衰竭（BNP明显升高）")
            suggestions.append("心脏超声，评估心功能分级，强心利尿治疗")
        elif bnp["value"] > 100:
            diagnosis.append("心脏负荷增加（BNP升高）")

    if ntprobnp and ntprobnp["status"] != "normal":
        findings.append(_fmt_val("NT-proBNP", ntprobnp["value"], ntprobnp["unit"], ntprobnp["status"]))
        if ntprobnp["value"] > 900:
            if "心力衰竭" not in " ".join(diagnosis):
                diagnosis.append("心力衰竭（NT-proBNP明显升高）")
                suggestions.append("心脏超声评估，利尿强心治疗")

    return findings, diagnosis, suggestions


def _interpret_inflammation(items):
    """炎症指标组解读"""
    crp = items.get("C反应蛋白")
    pct = items.get("降钙素原")
    saa = items.get("血清淀粉样蛋白A")

    findings = []
    diagnosis = []
    suggestions = []

    if pct:
        v = pct["value"]
        s = pct["status"]
        if s != "normal":
            findings.append(_fmt_val("降钙素原", v, pct["unit"], s))
            if v >= 10 or s == "critical":
                diagnosis.append("降钙素原重度升高（脓毒症/脓毒性休克风险）")
                suggestions.append("立即血培养（至少2套），评估脓毒症集束化治疗方案，尽快使用抗生素")
            elif v >= 2:
                diagnosis.append("降钙素原升高（细菌感染/脓毒症）")
                suggestions.append("血培养，感染病灶评估，启动抗生素治疗")
            elif v > 0.5:
                diagnosis.append("降钙素原轻度升高（感染可能）")

    if crp and crp["status"] != "normal":
        v = crp["value"]
        findings.append(_fmt_val("C反应蛋白", v, crp["unit"], crp["status"]))
        if v > 100:
            if not any("感染" in d or "脓毒" in d for d in diagnosis):
                diagnosis.append("C反应蛋白重度升高（严重炎症/感染）")
        elif v > 10:
            if not any("感染" in d for d in diagnosis):
                diagnosis.append("炎症反应")

    if saa and saa["status"] != "normal" and saa["deviation"] > 1.5:
        findings.append(_fmt_val("血清淀粉样蛋白A", saa["value"], saa["unit"], saa["status"]))
        if not diagnosis:
            diagnosis.append("急性炎症反应（SAA升高）")

    return findings, diagnosis, suggestions


def _interpret_coagulation(items):
    """凝血功能组解读"""
    pt = items.get("凝血酶原时间")
    aptt = items.get("活化部分凝血活酶时间")
    inr = items.get("国际标准化比值")
    fib = items.get("纤维蛋白原")
    dd = items.get("D-二聚体")

    findings = []
    diagnosis = []
    suggestions = []

    # DIC判断：多项凝血指标同时异常
    dic_score = 0
    if pt and pt["value"] > 14.5:
        dic_score += 1
    if aptt and aptt["value"] > 40:
        dic_score += 1
    if fib and fib["value"] < 2.0:
        dic_score += 2
    if dd and dd["value"] > 2:
        dic_score += 2

    if pt and pt["status"] != "normal":
        findings.append(_fmt_val("PT", pt["value"], pt["unit"], pt["status"]))
        if pt["value"] > 40 or pt["status"] == "critical":
            diagnosis.append("凝血酶原时间重度延长")

    if aptt and aptt["status"] != "normal" and aptt["deviation"] > 1.3:
        findings.append(_fmt_val("APTT", aptt["value"], aptt["unit"], aptt["status"]))

    if inr and inr["status"] != "normal":
        findings.append(_fmt_val("INR", inr["value"], inr["unit"], inr["status"]))
        if inr["value"] > 1.5:
            diagnosis.append("凝血功能异常")

    if fib and fib["status"] != "normal":
        findings.append(_fmt_val("纤维蛋白原", fib["value"], fib["unit"], fib["status"]))
        if fib["value"] < 1.0 or fib["status"] == "critical":
            diagnosis.append("纤维蛋白原重度降低")

    if dd and dd["status"] != "normal" and dd["deviation"] > 2:
        findings.append(_fmt_val("D-二聚体", dd["value"], dd["unit"], dd["status"]))
        if dd["value"] > 2:
            diagnosis.append("D-二聚体明显升高（血栓形成或溶栓？）")
            suggestions.append("排查肺栓塞、深静脉血栓，评估抗凝治疗")

    if dic_score >= 4:
        diagnosis = ["弥散性血管内凝血（DIC）风险"] + diagnosis
        suggestions.append("DIC风险：停止诱因，输注新鲜冰冻血浆/冷沉淀，血液科会诊")

    return findings, diagnosis, suggestions


def _interpret_blood_glucose(items):
    """血糖组解读"""
    glu = items.get("血糖")
    hba1c = items.get("糖化血红蛋白")

    findings = []
    diagnosis = []
    suggestions = []

    if glu:
        v = glu["value"]
        s = glu["status"]
        if s != "normal":
            findings.append(_fmt_val("血糖", v, glu["unit"], s))
            if v >= 33.3 or s == "critical":
                diagnosis.append("高血糖危急值（高渗高血糖/DKA风险）")
                suggestions.append("急查血气、血酮、尿酮，紧急胰岛素降糖，补液")
            elif v > 13.9:
                diagnosis.append("血糖重度升高")
                suggestions.append("强化降糖，监测血酮体")
            elif v > 6.1:
                diagnosis.append("血糖升高")
            elif v < 2.5 or s == "critical":
                diagnosis.append("低血糖（危急）")
                suggestions.append("立即50%葡萄糖静推，监测血糖至正常")
            elif v < 3.9:
                diagnosis.append("低血糖")
                suggestions.append("口服/静脉补糖，查找低血糖原因")

    if hba1c and hba1c["status"] != "normal":
        findings.append(_fmt_val("糖化血红蛋白", hba1c["value"], hba1c["unit"], hba1c["status"]))
        if hba1c["value"] > 9:
            diagnosis.append("长期血糖控制不良（HbA1c重度升高）")
        elif hba1c["value"] > 7:
            diagnosis.append("血糖控制欠佳（HbA1c升高）")

    return findings, diagnosis, suggestions


# 各系统解读函数映射
_INTERP_FUNCS = {
    "肾功能":    _interpret_renal,
    "电解质":    _interpret_electrolyte,
    "血常规":    _interpret_blood_routine,
    "肝功能":    _interpret_liver,
    "心肌标志物": _interpret_cardiac,
    "炎症指标":  _interpret_inflammation,
    "凝血功能":  _interpret_coagulation,
    "血糖":      _interpret_blood_glucose,
}


# ─────────────────────────────────────────
# 5. 主分析器类
# ─────────────────────────────────────────
class LabAnalyzer:
    """检验结果分析器（分组联合分析版）"""

    # 报告阈值：偏离上/下限1.05倍以内视为临床无意义，不收录
    # 1.05~1.2倍为轻度，纳入分析但不单独标注；>1.2倍为中度以上，明确报告
    MILD_THRESHOLD = 1.05

    def parse_lab_structured(self, lab_text):
        """把检验原文解析为 LabSnapshot。

        与 analyze() 的 assessed 不同：这里**保留所有能识别到的指标**
        （含正常项和轻度异常项），以便后续病程 diff 能识别"由异常转正常"。
        """
        from core.models import LabSnapshot, StructuredLabItem

        snap = LabSnapshot(raw_text=lab_text or "")
        raw_items = _parse_lab_text(lab_text)
        if not raw_items:
            return snap

        for name, value, unit in raw_items:
            canon = _resolve_name(name)
            if not canon or canon not in CANON_REF:
                continue
            ref = CANON_REF[canon]
            status = _get_status(value, ref)
            deviation = _deviation_ratio(value, ref, status)
            # 以 canonical_name 为键；若同一次检验出现重复，保留更异常的那次
            existing = snap.items.get(canon)
            if existing is not None:
                # 偏离更大的优先；status=critical 总是优先
                if existing.status == "critical":
                    continue
                if status != "critical" and deviation <= existing.deviation:
                    continue
            snap.items[canon] = StructuredLabItem(
                canonical_name=canon,
                raw_name=name,
                value=float(value),
                unit=(unit or ref.get("unit", "")),
                status=status,
                deviation=float(deviation),
                group=ref.get("group", "其他"),
            )
        return snap

    def analyze(self, lab_text):
        """
        主分析函数，返回临床报告字符串。
        格式：检验结果提示：[异常指标] + 综合考虑为[诊断] + 建议[处理]。
        """
        raw_items = _parse_lab_text(lab_text)
        if not raw_items:
            return "检验结果提示：所提供文本未能解析到有效检验项目，请检查输入格式（示例：肌酐 452 μmol/L，尿素 28 mmol/L）。"

        # 解析并评估每个指标
        assessed = {}  # canonical_name -> dict
        for name, value, unit in raw_items:
            canon = _resolve_name(name)
            if not canon or canon not in CANON_REF:
                continue
            ref = CANON_REF[canon]
            status = _get_status(value, ref)
            deviation = _deviation_ratio(value, ref, status)

            # 过滤轻度异常（仅当无危急值且偏离<=1.2倍时跳过）
            if status == "normal":
                continue
            if status != "critical" and deviation < self.MILD_THRESHOLD:
                continue

            if canon not in assessed:
                assessed[canon] = {
                    "value": value,
                    "unit": unit or ref.get("unit", ""),
                    "status": status,
                    "deviation": deviation,
                    "group": ref.get("group", "其他"),
                }

        if not assessed:
            return "检验结果提示：所提供检验指标均在正常范围内（或偏差在轻度范围内），暂无明显临床异常。"

        # 按系统分组
        groups = {}
        for canon, info in assessed.items():
            g = info["group"]
            if g not in groups:
                groups[g] = {}
            groups[g][canon] = info

        # 对每个组进行解读
        all_findings = []
        all_diagnosis = []
        all_suggestions = []

        for group_name, group_items in groups.items():
            interp_func = _INTERP_FUNCS.get(group_name)
            if interp_func:
                findings, diagnosis, suggestions = interp_func(group_items)
                # 去重
                for f in findings:
                    if f and f not in all_findings:
                        all_findings.append(f)
                for d in diagnosis:
                    if d and d not in all_diagnosis:
                        all_diagnosis.append(d)
                for s in suggestions:
                    if s and s not in all_suggestions:
                        all_suggestions.append(s)

        # 跨系统综合判断
        all_diagnosis, all_suggestions = self._cross_system_synthesis(
            assessed, all_diagnosis, all_suggestions
        )

        # 组装输出
        parts = []
        if all_findings:
            findings_text = "、".join(f for f in all_findings if f)
            parts.append("检验结果提示：" + findings_text)
        else:
            parts.append("检验结果提示：存在以下异常")

        if all_diagnosis:
            diag_text = "、".join(all_diagnosis)
            parts.append("综合考虑为" + diag_text)

        if all_suggestions:
            # 合并建议，去重
            seen = set()
            unique_sugg = []
            for s in all_suggestions:
                key = s[:20]
                if key not in seen:
                    seen.add(key)
                    unique_sugg.append(s)
            sugg_text = "；".join(unique_sugg[:4])
            parts.append("建议" + sugg_text)

        result = "，".join(parts)
        if not result.endswith("。"):
            result += "。"
        return result

    def _cross_system_synthesis(self, assessed, diagnosis, suggestions):
        """跨系统综合判断，识别复合临床综合征"""
        has = lambda name: name in assessed

        # 急性肾损伤综合征
        aki = has("肌酐") and assessed["肌酐"]["value"] > 106
        high_k = has("钾") and assessed["钾"]["value"] > 5.5
        low_hco3 = has("碳酸氢根") and assessed["碳酸氢根"]["value"] < 22
        renal_anemia = has("血红蛋白") and assessed["血红蛋白"]["value"] < 100

        if aki and (high_k or low_hco3):
            combo_parts = []
            if high_k:
                combo_parts.append("高钾血症")
            if low_hco3:
                combo_parts.append("代谢性酸中毒")
            if renal_anemia:
                combo_parts.append("肾性贫血")
            if combo_parts:
                diag = "急性肾损伤伴" + "、".join(combo_parts)
                # 替换重复诊断
                diagnosis = [d for d in diagnosis if "肾损伤" not in d and "肾功能" not in d
                             and "高钾" not in d and "代谢性酸中毒" not in d and "贫血" not in d
                             and "酸中毒" not in d]
                diagnosis.insert(0, diag)
                if high_k:
                    suggestions.insert(0, "急查心电图（高钾风险），葡萄糖酸钙10mL静推，评估肾替代治疗指征")

        # 脓毒症综合征
        high_pct = has("降钙素原") and assessed["降钙素原"]["value"] >= 2
        high_crp = has("C反应蛋白") and assessed["C反应蛋白"]["value"] > 100
        high_wbc = has("白细胞计数") and assessed["白细胞计数"]["value"] > 12
        organ_injury = aki or (has("丙氨酸氨基转移酶") and assessed["丙氨酸氨基转移酶"]["value"] > 80)

        if high_pct and (high_crp or high_wbc):
            if organ_injury:
                sepsis = "脓毒症伴器官功能损伤（脓毒性休克风险）"
            else:
                sepsis = "脓毒症"
            diagnosis = [d for d in diagnosis if "感染" not in d and "炎症" not in d]
            diagnosis.insert(0, sepsis)
            suggestions.insert(0, "启动脓毒症集束化治疗：1h内血培养+抗生素，维持平均动脉压≥65mmHg")

        # 急性心肌梗死
        high_tni = has("肌钙蛋白I") and assessed["肌钙蛋白I"]["value"] > 0.5
        high_ckmb = has("肌酸激酶同工酶") and assessed["肌酸激酶同工酶"]["deviation"] > 2

        if high_tni and high_ckmb:
            if "急性心肌梗死" not in " ".join(diagnosis):
                diagnosis.insert(0, "急性心肌梗死（AMI）高度可疑")
                suggestions.insert(0, "立即心电图，心内科急会诊，启动胸痛中心救治流程")

        # 肝衰竭风险
        very_high_alt = has("丙氨酸氨基转移酶") and assessed["丙氨酸氨基转移酶"]["value"] > 500
        high_tbil = has("总胆红素") and assessed["总胆红素"]["value"] > 100
        low_alb = has("白蛋白") and assessed["白蛋白"]["value"] < 30
        long_pt = has("凝血酶原时间") and assessed["凝血酶原时间"]["value"] > 20

        if very_high_alt and high_tbil and (low_alb or long_pt):
            diagnosis.insert(0, "急性肝功能衰竭风险")
            suggestions.insert(0, "禁用肝毒性药物，评估人工肝支持/肝移植指征，消化内科紧急会诊")

        return diagnosis, suggestions

    def analyze_with_triggers(self, lab_text):
        """返回 (综合报告, 触发要素摘要)"""
        report = self.analyze(lab_text)

        raw_items = _parse_lab_text(lab_text)
        triggers = []
        for name, value, unit in raw_items[:8]:
            canon = _resolve_name(name)
            if not canon or canon not in CANON_REF:
                continue
            ref = CANON_REF[canon]
            status = _get_status(value, ref)
            if status in ("critical", "high", "low"):
                u = unit or ref.get("unit", "")
                flag = {"critical": "危急", "high": "↑", "low": "↓"}.get(status, "")
                triggers.append("{0}{1}{2}{3}".format(name, value, u, flag))

        triggers_text = "触发要素：" + ("，".join(triggers[:6]) if triggers else "无明显异常")
        return report, triggers_text
