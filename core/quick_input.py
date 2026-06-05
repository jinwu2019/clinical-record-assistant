"""Split one quick paste block into likely record sections.

The quick paste area is meant for messy HIS/OCR text.  The splitter therefore
uses section labels, current section context, and weighted clinical hints rather
than a single keyword priority.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Dict, Iterable, List, Optional, Tuple


@dataclass
class QuickSections:
    history: str = ""
    labs: str = ""
    orders: str = ""
    formula: str = ""
    daily: str = ""


LAB_HINT_RE = re.compile(
    r"(血球仪|生化仪|尿液流水线|凝血|CS\d+|VITROS|XN\d*|UF\d*|血常规|尿常规|生化|"
    r"血红蛋白|白细胞|红细胞|血小板|中性粒|淋巴细胞|红细胞比积|平均红细胞|MCV|MCH|MCHC|"
    r"白蛋白|总蛋白|胆碱酯酶|C[-]?反应蛋白|CRP|降钙素原|PCT|SAA|血清淀粉样蛋白|"
    r"D[-]?二聚体|FDP|纤维蛋白|凝血酶原时间|凝血酶时间|抗凝血酶|"
    r"肌酐|尿素|尿酸|eGFR|肾小球滤过率|钾|钠|氯|钙|镁|磷|血糖|葡萄糖|乳酸|"
    r"淀粉酶|脂肪酶|尿淀粉酶|ALT|AST|ALP|GGT|胆红素|总胆红素|直接胆红素|"
    r"肌酸激酶|肌红蛋白|肌钙蛋白|BNP|B型钠尿肽|CEA|AFP|CA19[-]?9|CA125|CA153|"
    r"TSH|FT3|FT4|T3|T4|尿白细胞|尿红细胞|尿蛋白|尿隐血|亚硝酸盐|白细胞酯酶|"
    r"pH|PaO2|PaCO2|氧分压|二氧化碳分压)"
)
LAB_UNIT_RE = re.compile(
    r"(g/L|mg/L|ng/ml|ng/mL|ug/mL|U/L|UL|mmol/L|mmoL|mmoUL|umol/L|umoL|"
    r"×10\^?\d+/L|10\^?\d+/L|/HP|/uL|/ul|pg/ml|pg/mL|%)",
    re.IGNORECASE,
)
ABNORMAL_RE = re.compile(r"(↑|↓|↗|↘|\bH\b|\bL\b|高|低|阳性|弱阳性|\+{1,3}|异常)", re.IGNORECASE)
DATE_RE = re.compile(r"20\d{2}[-/.年]\d{1,2}[-/.月]\d{1,2}")
VALUE_RE = re.compile(r"\d+(?:\.\d+)?")

ORDER_HINT_RE = re.compile(
    r"(静脉点滴|静脉滴注|静滴|静推|肌肉注射|肌注|皮下注射|口服|经口|外用|纳肛|含漱|吸入|雾化|吸氧|"
    r"\bqd\b|\bbid\b|\btid\b|\bqid\b|\bqn\b|\bst\b|\bprn\b|q\d+h|"
    r"注射液|注射用|片|胶囊|颗粒|混悬液|口服液|合剂|乳剂|栓|滴丸|喷雾剂|"
    r"抗感染|护胃|营养支持|补液|止痛|镇痛|止吐|化疗|靶向|免疫治疗|抗凝|利尿|备血|输注|"
    r"针灸|艾灸|穴位贴敷|耳穴|中药封包|中药塌渍|中药熏洗)",
    re.IGNORECASE,
)
ORDER_MED_RE = re.compile(
    r"(头孢|哌拉西林|莫西沙星|亚胺培南|奥美拉唑|泮托拉唑|雷尼替丁|托烷司琼|"
    r"昂丹司琼|羟考酮|吗啡|曲马多|氨溴索|氯化钾|白蛋白|氨基酸|脂肪乳|"
    r"甘露醇|呋塞米|托拉塞米|多巴胺|间羟胺|地塞米松|维生素K|康艾|消癌平|"
    r"清开灵|大蒜素|甲地孕酮|贝伐珠单抗|替雷利珠单抗|奥沙利铂|卡培他滨)"
)

HERB_RE = re.compile(
    r"(黄芪|党参|太子参|人参|西洋参|白术|茯苓|陈皮|半夏|法半夏|甘草|炙甘草|麦冬|"
    r"当归|川芎|白芍|赤芍|熟地|生地|丹参|鸡血藤|砂仁|枳壳|枳实|厚朴|"
    r"薏苡仁|山药|山茱萸|茵陈|栀子|大黄|柴胡|黄芩|黄连|蒲公英|"
    r"半枝莲|白花蛇舌草|蛇舌草|女贞子|旱莲草|玄参|北沙参|南沙参|"
    r"浙贝母|瓜蒌|郁金|莪术|三棱|桃仁|红花|延胡索|佛手|木香|莱菔子|"
    r"焦三仙|神曲|麦芽|谷芽|鸡内金|枸杞子|杜仲|续断|牛膝)"
)
DOSE_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:g|G|克)")
HERB_DOSE_RE = re.compile(HERB_RE.pattern + r"[^，。；;\n]{0,8}?" + DOSE_RE.pattern)

LAB_LABEL_RE = re.compile(r"^(化验|化验单|检验|检验结果|实验室检查|复查化验|新出化验)\s*[:：]?\s*(.*)$")
ORDER_LABEL_RE = re.compile(r"^(医嘱|长期医嘱|临时医嘱|治疗医嘱|用药|治疗|目前治疗|治疗上)\s*[:：]?\s*(.*)$")
FORMULA_LABEL_RE = re.compile(r"^(中药处方|中药方|中药汤剂|方药|方剂|处方|草药|汤药)\s*[:：]?\s*(.*)$")
DAILY_LABEL_RE = re.compile(
    r"^(今日病情|今日症状|今日|今晨|目前患者|查房|今日查体|生命体征|饮食睡眠二便|出入量|治疗反应|医生意见)\s*[:：]?\s*(.*)$"
)
HISTORY_LABEL_RE = re.compile(
    r"^(姓名|性别|年龄|床号|住院号|主诉|现病史|既往史|个人史|婚育史|月经史|家族史|过敏史|"
    r"手术史|输血史|传染病史|体格检查|查体|专科检查|辅助检查|外院检查|入院诊断|"
    r"西医诊断|中医诊断|中医证型|证型|舌脉|望闻问切)\s*[:：]?\s*(.*)$"
)
SECTION_MARKERS = [
    "中医证型", "中医诊断", "西医诊断", "长期医嘱", "临时医嘱", "治疗医嘱", "中药处方", "中药汤剂",
    "今日病情", "今日症状", "今日查体", "生命体征", "治疗反应", "检验结果", "实验室检查",
    "体格检查", "外院检查", "辅助检查", "入院诊断", "现病史", "既往史", "个人史", "家族史",
    "过敏史", "主诉", "查体", "化验单", "化验", "检验", "医嘱", "用药", "治疗上", "方药", "方剂", "证型",
]
SECTION_MARKER_RE = re.compile(r"([；;。]\s*)(" + "|".join(map(re.escape, SECTION_MARKERS)) + r"\s*[:：])")


def split_quick_input(text: str) -> QuickSections:
    sections = QuickSections()
    buckets: Dict[str, List[str]] = {"history": [], "labs": [], "orders": [], "formula": [], "daily": []}
    current: Optional[str] = None
    for piece in _pieces(text or ""):
        kind, pure_heading = _classify(piece, current)
        if pure_heading:
            current = kind
            continue
        buckets[kind].append(piece.strip())
        if kind == "history" and _has_embedded_lab(piece):
            buckets["labs"].append(piece.strip())
        current = kind
    sections.history = "\n".join(buckets["history"]).strip()
    sections.labs = "\n".join(buckets["labs"]).strip()
    sections.orders = "\n".join(buckets["orders"]).strip()
    sections.formula = "\n".join(buckets["formula"]).strip()
    sections.daily = "\n".join(buckets["daily"]).strip()
    return sections


def _pieces(text: str) -> Iterable[str]:
    normalized = (
        text.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\u3000", " ")
        .replace("： ", "：")
        .replace(": ", ":")
    )
    paragraphs = re.split(r"\n\s*\n+", normalized)
    for paragraph in paragraphs:
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        for line in paragraph.split("\n"):
            line = line.strip()
            if not line:
                continue
            for section_part in _split_by_section_markers(line):
                for piece in _split_by_semicolon(section_part):
                    piece = piece.strip(" \t\r\n")
                    if piece:
                        yield piece


def _split_by_section_markers(line: str) -> List[str]:
    marked = SECTION_MARKER_RE.sub(lambda m: m.group(1).rstrip() + "\n" + m.group(2), line)
    parts = [p.strip() for p in marked.splitlines() if p.strip()]
    return parts or [line]


def _split_by_semicolon(line: str) -> List[str]:
    if len(line) < 80 and not re.search(r"[；;]", line):
        return [line]
    parts = [p.strip() for p in re.split(r"[；;]+", line) if p.strip()]
    return parts or [line]


def _classify(piece: str, current: Optional[str] = None) -> Tuple[str, bool]:
    compact = _compact(piece)
    label_kind, pure_heading = _label_kind(piece)
    scores = {
        "history": 0,
        "labs": 0,
        "orders": 0,
        "formula": 0,
        "daily": 0,
    }
    if label_kind:
        scores[label_kind] += 7
    if current:
        scores[current] += 1

    herb_dose_count = len(HERB_DOSE_RE.findall(compact))
    if herb_dose_count >= 2:
        scores["formula"] += 10 + herb_dose_count
    elif herb_dose_count == 1 and FORMULA_LABEL_RE.match(piece.strip()):
        scores["formula"] += 8
    elif HERB_RE.search(compact) and DOSE_RE.search(compact):
        scores["formula"] += 8
    if re.search(r"(水煎服|煎服|每日一剂|日一剂|分服|代煎|冲服)", compact):
        scores["formula"] += 4

    if LAB_HINT_RE.search(compact):
        scores["labs"] += 4
    if LAB_UNIT_RE.search(compact):
        scores["labs"] += 2
    if ABNORMAL_RE.search(compact):
        scores["labs"] += 2
    if DATE_RE.search(compact) and (LAB_HINT_RE.search(compact) or LAB_UNIT_RE.search(compact)):
        scores["labs"] += 3
    if re.search(r"\d+(?:\.\d+)?\s*[-~]\s*\d+(?:\.\d+)?", compact):
        scores["labs"] += 2
    if VALUE_RE.search(compact) and LAB_HINT_RE.search(compact) and not ORDER_HINT_RE.search(compact):
        scores["labs"] += 2

    if ORDER_HINT_RE.search(compact):
        scores["orders"] += 5
    if ORDER_MED_RE.search(compact):
        scores["orders"] += 2
    if re.search(r"\d+(?:\.\d+)?\s*(?:mg|g|ml|mL|u|U|IU)", compact, flags=re.IGNORECASE) and ORDER_HINT_RE.search(compact):
        scores["orders"] += 2
    if re.search(r"(护理|饮食|监测|吸氧|雾化|备血|输注|禁食|低盐|流质|半流质|卧床|记录出入量|悬浮红细胞)", compact):
        scores["orders"] += 5
    if re.search(r"(备红细胞|备.*红细胞|输血)", compact):
        scores["orders"] += 6

    if re.search(r"(今日|今晨|目前患者|较前|查房|生命体征|体温|血压|脉搏|呼吸|饮食|睡眠|二便|出入量|治疗反应)", compact):
        scores["daily"] += 4
    if re.search(r"(主诉|现病史|既往史|肿瘤|术后|化疗后|放疗后|靶向治疗后|免疫治疗后|入院|外院|病理|CT|MRI|胃镜|肠镜|查体|舌|脉)", compact):
        scores["history"] += 3
    if re.search(r"(化疗后|放疗后|靶向治疗后|免疫治疗后)", compact):
        scores["history"] += 4
        if not re.search(r"(医嘱|方案|奥沙利铂|卡培他滨|贝伐珠单抗|替雷利珠单抗|静脉|口服)", compact):
            scores["orders"] -= 5

    if _looks_like_patent_or_injection(compact) and herb_dose_count < 2:
        scores["orders"] += 4
        scores["formula"] -= 4

    strong_order = _has_strong_order_hint(compact) or label_kind == "orders"
    if scores["formula"] >= 8 and not (strong_order and herb_dose_count < 2):
        return "formula", pure_heading
    if (
        scores["orders"] >= 5
        and scores["orders"] >= scores["labs"] - 1
        and herb_dose_count < 2
        and (label_kind != "history" or strong_order)
    ):
        return "orders", pure_heading
    if scores["labs"] >= 6 and scores["labs"] >= scores["orders"] and scores["labs"] >= scores["daily"]:
        return "labs", pure_heading
    if scores["daily"] >= 6 and scores["daily"] >= scores["history"]:
        return "daily", pure_heading
    if label_kind:
        return label_kind, pure_heading
    if scores["orders"] >= 5:
        return "orders", pure_heading
    if scores["labs"] >= 5:
        return "labs", pure_heading
    if scores["daily"] >= 5:
        return "daily", pure_heading
    return current or "history", pure_heading


def _label_kind(piece: str) -> Tuple[Optional[str], bool]:
    stripped = piece.strip()
    for kind, regex in (
        ("labs", LAB_LABEL_RE),
        ("orders", ORDER_LABEL_RE),
        ("formula", FORMULA_LABEL_RE),
        ("daily", DAILY_LABEL_RE),
        ("history", HISTORY_LABEL_RE),
    ):
        match = regex.match(stripped)
        if match:
            body = match.group(2).strip() if match.lastindex and match.lastindex >= 2 else ""
            return kind, not bool(body)
    return None, False


def _compact(text: str) -> str:
    compact = re.sub(r"\s+", "", text or "")
    return (
        compact.replace("＃", "")
        .replace("#", "")
        .replace("＾", "^")
        .replace("：", ":")
        .replace("（", "(")
        .replace("）", ")")
        .replace("１", "1")
        .replace("０", "0")
    )


def _looks_like_patent_or_injection(compact: str) -> bool:
    return bool(re.search(r"(注射液|注射用|片|胶囊|颗粒|口服液|合剂|混悬液|栓|滴丸)", compact))


def _has_strong_order_hint(compact: str) -> bool:
    return bool(
        re.search(
            r"(静脉点滴|静脉滴注|静滴|静推|肌肉注射|肌注|皮下注射|口服|经口|外用|纳肛|"
            r"注射液|注射用|片|胶囊|颗粒|混悬液|口服液|合剂|乳剂|栓|"
            r"\bqd\b|\bbid\b|\btid\b|\bqid\b|\bqn\b|\bst\b|q\d+h|"
            r"护理|饮食|监测|吸氧|雾化|备血|备红细胞|输注|禁食|低盐|流质|半流质|卧床|"
            r"针灸|艾灸|穴位贴敷|耳穴|中药封包)",
            compact,
            flags=re.IGNORECASE,
        )
    )


def _has_embedded_lab(piece: str) -> bool:
    compact = _compact(piece)
    return bool(LAB_HINT_RE.search(compact) and LAB_UNIT_RE.search(compact) and VALUE_RE.search(compact))
