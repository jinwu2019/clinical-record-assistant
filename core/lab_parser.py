"""Flexible pasted-lab parser for record writing.

It accepts imperfect HIS copy-paste text and extracts what can be identified.
Unclear lines are preserved for human confirmation.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import re
from typing import Dict, List, Optional, Tuple

from core.lab_analyzer import ALIAS_MAP, CANON_REF
from core.rule_loader import load_rule_file


DATE_RE = re.compile(r"(?P<y>20\d{2})[-/年.](?P<m>\d{1,2})[-/月.](?P<d>\d{1,2})日?|(?P<m2>\d{1,2})月(?P<d2>\d{1,2})日")
ITEM_RE = re.compile(
    r"^\s*(?P<name>[\u4e00-\u9fffA-Za-z0-9+\-()%（）\.αβγ/ ]{1,34}?)\s*[:：]?\s*"
    r"(?P<value>[<>]?\s*-?\d+(?:\.\d+)?)\s*"
    r"(?P<unit>[A-Za-zμµ%/·\^\d×xX⁰¹²³⁴⁵⁶⁷⁸⁹+\-.]*[/A-Za-zμµ%·\^\d×xX⁰¹²³⁴⁵⁶⁷⁸⁹+\-.]*)?\s*"
    r"(?P<rest>.*)$"
)
MARKER_RE = re.compile(
    r"^\s*(?P<name>CA19-9|CA199|CA125|CEA|AFP)\s*[:：]?\s*"
    r"(?P<value>[<>]?\s*-?\d+(?:\.\d+)?)\s*"
    r"(?P<unit>[A-Za-zμµ%/·\^\d×xX⁰¹²³⁴⁵⁶⁷⁸⁹+\-.]*)?\s*"
    r"(?P<rest>.*)$",
    re.I,
)
QUAL_RE = re.compile(
    r"^\s*(?P<name>[\u4e00-\u9fffA-Za-z0-9+\-()%（）\.αβγ/ ]{1,34}?)\s*[:：]?\s*"
    r"(?P<qual>(?:\d?\+)|阳性|阴性|弱阳性|可疑阳性)\s*(?P<rest>.*)$"
)
RANGE_RE = re.compile(r"(?P<low>-?\d+(?:\.\d+)?)\s*[-~～—]\s*(?P<high>-?\d+(?:\.\d+)?)")


@dataclass
class ParsedLabItem:
    date: str = ""
    raw_name: str = ""
    canonical_name: str = ""
    value: float = 0.0
    unit: str = ""
    ref_range: str = ""
    flag: str = ""
    status: str = "normal"
    group: str = "其他"
    raw_line: str = ""
    uncertain: bool = False

    def to_dict(self) -> Dict:
        return asdict(self)


class LabParser:
    def __init__(self):
        self.rules = load_rule_file("lab_rules.json")
        self.extra_aliases = {}
        self.extra_refs = {}
        for item in self.rules.get("items", []):
            canonical = item.get("name", "")
            if not canonical:
                continue
            self.extra_refs[canonical] = item
            for alias in item.get("aliases", []):
                self.extra_aliases[_norm(alias)] = canonical
            self.extra_aliases[_norm(canonical)] = canonical

    def parse(self, text: str) -> Tuple[List[ParsedLabItem], List[str]]:
        items: List[ParsedLabItem] = []
        unparsed: List[str] = []
        current_date = ""
        for raw_line, source in self._candidate_lines(text):
            line = raw_line.strip()
            if not line:
                continue
            date = self._parse_date(line)
            if date:
                current_date = date
                line_wo_date = DATE_RE.sub(" ", line).strip(" ：:，,;；\t")
                if not line_wo_date:
                    continue
                line = line_wo_date
            line = _strip_instrument_prefix(line)
            if _looks_like_order_text(line):
                continue
            parsed = self._parse_line(line, current_date, raw_line, source)
            if parsed:
                items.append(parsed)
            else:
                unparsed.append(raw_line)
        return items, unparsed

    def _candidate_lines(self, text: str) -> List[Tuple[str, str]]:
        text = _normalize_text(text or "")
        pieces = []
        for line in text.splitlines():
            source = _detect_source(line)
            # HIS/OCR commonly exports one date/instrument line containing many
            # comma-separated items without colons, e.g. "#白蛋白24.2g/L，#脂肪酶417U/L".
            # Split broadly first; medication/order-looking fragments are filtered later.
            sub = re.split(r"[,，;；]+", line)
            pieces.extend((s, source) for s in sub if s.strip())
        return pieces

    def _parse_date(self, line: str) -> str:
        m = DATE_RE.search(line)
        if not m:
            return ""
        if m.group("y"):
            return "{0}-{1:02d}-{2:02d}".format(int(m.group("y")), int(m.group("m")), int(m.group("d")))
        return "{0:02d}-{1:02d}".format(int(m.group("m2")), int(m.group("d2")))

    def _parse_line(self, line: str, date: str, raw_line: str, source: str = "") -> Optional[ParsedLabItem]:
        clean = _strip_noise(line).replace("↑", " ↑ ").replace("↓", " ↓ ")
        q = QUAL_RE.match(clean)
        if q:
            raw_name = re.sub(r"\s+", "", q.group("name") or "").strip("：:")
            if not raw_name:
                return None
            canonical = self._resolve(raw_name, source=source)
            qual = (q.group("qual") or "").replace("＋", "+")
            status = "normal" if "阴性" in qual else "abnormal"
            return ParsedLabItem(
                date=date,
                raw_name=raw_name,
                canonical_name=canonical or raw_name,
                value=0.0,
                unit="",
                ref_range="",
                flag=status,
                status=status,
                group=self._group(canonical),
                raw_line=raw_line.strip(),
                uncertain=not bool(canonical),
            )
        marker = MARKER_RE.match(clean)
        if marker:
            raw_name = marker.group("name") or ""
            value_text = (marker.group("value") or "").replace(" ", "")
            try:
                value = float(value_text.replace("<", "").replace(">", ""))
            except ValueError:
                return None
            unit = _clean_unit((marker.group("unit") or "").strip())
            rest = (marker.group("rest") or "").strip()
            canonical = self._resolve(raw_name, source=source)
            ref_low, ref_high, ref_range = self._find_ref(canonical, rest)
            flag = self._find_flag(clean)
            status = self._status(value, flag, ref_low, ref_high)
            return ParsedLabItem(
                date=date,
                raw_name=raw_name,
                canonical_name=canonical or raw_name,
                value=value,
                unit=unit or self._default_unit(canonical),
                ref_range=ref_range,
                flag=flag,
                status=status,
                group=self._group(canonical),
                raw_line=raw_line.strip(),
                uncertain=not bool(canonical),
            )
        m = ITEM_RE.match(clean)
        if not m:
            return None
        raw_name = re.sub(r"\s+", "", m.group("name") or "").strip("：:")
        if not raw_name:
            return None
        value_text = (m.group("value") or "").replace(" ", "")
        try:
            value = float(value_text.replace("<", "").replace(">", ""))
        except ValueError:
            return None
        unit = _clean_unit((m.group("unit") or "").strip())
        rest = (m.group("rest") or "").strip()
        canonical = self._resolve(raw_name, source=source)
        ref_low, ref_high, ref_range = self._find_ref(canonical, rest)
        flag = self._find_flag(clean)
        status = self._status(value, flag, ref_low, ref_high)
        group = self._group(canonical)
        return ParsedLabItem(
            date=date,
            raw_name=raw_name,
            canonical_name=canonical or raw_name,
            value=value,
            unit=unit or self._default_unit(canonical),
            ref_range=ref_range,
            flag=flag,
            status=status,
            group=group,
            raw_line=raw_line.strip(),
            uncertain=not bool(canonical),
        )

    def _resolve(self, name: str, source: str = "") -> str:
        key = _norm(name)
        if source == "尿常规":
            urine_map = {
                "红细胞": "尿红细胞",
                "白细胞": "尿白细胞",
                "尿镜检红细胞": "尿红细胞",
                "镜检红细胞": "尿红细胞",
                "管型": "尿管型",
                "结晶": "尿结晶",
                "粘液丝": "尿粘液丝",
                "粘丝": "尿粘液丝",
            }
            if name in urine_map:
                return urine_map[name]
        if key in self.extra_aliases:
            return self.extra_aliases[key]
        if key in ALIAS_MAP:
            return ALIAS_MAP[key]
        if name in CANON_REF:
            return name
        for alias, canonical in ALIAS_MAP.items():
            if key == _norm(alias):
                return canonical
        stripped = re.sub(r"(测定|结果|浓度|含量|量|质)$", "", name)
        if stripped and stripped != name:
            return self._resolve(stripped, source=source)
        if name.startswith("血") and len(name) > 1:
            resolved = self._resolve(name[1:], source=source)
            if resolved:
                return resolved
        return ""

    def _find_ref(self, canonical: str, rest: str) -> Tuple[Optional[float], Optional[float], str]:
        m = RANGE_RE.search(rest or "")
        if m:
            low = float(m.group("low"))
            high = float(m.group("high"))
            return low, high, "{0}-{1}".format(m.group("low"), m.group("high"))
        if canonical in CANON_REF:
            ref = CANON_REF[canonical]
            return ref.get("low"), ref.get("high"), _fmt_ref(ref.get("low"), ref.get("high"))
        if canonical in self.extra_refs:
            ref = self.extra_refs[canonical]
            return ref.get("low"), ref.get("high"), _fmt_ref(ref.get("low"), ref.get("high"))
        return None, None, ""

    def _find_flag(self, line: str) -> str:
        if "↓" in line or re.search(r"(^|\s)(L|LOW|低)(\s|$)", line, re.I):
            return "low"
        if "↑" in line or re.search(r"(^|\s)(H|HIGH|高)(\s|$)", line, re.I):
            return "high"
        if "异常" in line:
            return "abnormal"
        return ""

    def _status(self, value: float, flag: str, low: Optional[float], high: Optional[float]) -> str:
        if low is not None and value < low:
            return "low"
        if high is not None and value > high:
            return "high"
        # OCR or HIS arrows are useful hints, but reference ranges are safer when known.
        if flag == "low" and low is None:
            return "low"
        if flag == "high" and high is None:
            return "high"
        if flag == "abnormal":
            return "abnormal"
        return "normal"

    def _group(self, canonical: str) -> str:
        if canonical in CANON_REF:
            return CANON_REF[canonical].get("group", "其他")
        return self.extra_refs.get(canonical, {}).get("group", "其他")

    def _default_unit(self, canonical: str) -> str:
        if canonical in CANON_REF:
            return CANON_REF[canonical].get("unit", "")
        return self.extra_refs.get(canonical, {}).get("unit", "")


def _norm(text: str) -> str:
    return re.sub(
        r"\s+",
        "",
        (text or "").lower().replace("（原）", "原").replace("(原)", "原").replace("-", "")
    )


def _fmt_ref(low, high) -> str:
    if low is None and high is None:
        return ""
    return "{0}-{1}".format("" if low is None else low, "" if high is None else high)


def _normalize_text(text: str) -> str:
    for src, dst in {
        "＃": "#",
        "：": ":",
        "，": ",",
        "；": ";",
        "＋": "+",
        "％": "%",
        "＾": "^",
        "（": "(",
        "）": ")",
        "\t": " ",
        "㎎": "mg",
        "µ": "μ",
    }.items():
        text = text.replace(src, dst)
    text = re.sub(r"\b(CA199|CA19-9|CA125|CEA|AFP)(?=\d)", r"\1 ", text, flags=re.I)
    return text


def _strip_instrument_prefix(line: str) -> str:
    line = line.strip()
    line = line.replace("：", ":")
    if ":" in line:
        before, after = line.split(":", 1)
        if after.strip().startswith("#") or re.search(r"[\u4e00-\u9fffA-Za-z].*\d", after):
            if re.search(r"\d|仪|流水线|血球|生化|TES|MAGIC|CS|VITROS|XN|UF", before, re.I):
                return after.strip()
    return line


def _detect_source(line: str) -> str:
    head = (line or "").split(":", 1)[0]
    if re.search(r"尿液|尿常规|尿沉渣|UF", head, re.I):
        return "尿常规"
    if re.search(r"血球|血常规|XN|CBC", head, re.I):
        return "血常规"
    if re.search(r"凝血|CS", head, re.I):
        return "凝血功能"
    if re.search(r"MAGIC|肌钙|肌红|心肌", head, re.I):
        return "心肌标志物"
    if re.search(r"生化|VITROS", head, re.I):
        return "生化"
    return ""


def _strip_noise(line: str) -> str:
    line = _strip_instrument_prefix(line)
    line = line.strip(" \t\r\n，,；;")
    return re.sub(r"^[#＃\]\[【】\s]+", "", line)


def _looks_like_order_text(line: str) -> bool:
    """Avoid treating medication orders as lab items when paste regions are mixed."""
    s = (line or "").lower()
    route_words = [
        "静脉点滴", "静脉滴注", "静滴", "静推", "肌肉注射", "皮下注射",
        "口服", "po", "qd", "bid", "tid", "q12h", "q8h", "st", "自备", "外用", "纳肛",
    ]
    drug_forms = [
        "注射液", "注射用", "片", "胶囊", "颗粒", "合剂", "混悬液",
        "滴丸", "栓", "支", "袋", "瓶", "盒",
    ]
    if any(w in s for w in route_words) and any(w in s for w in drug_forms):
        return True
    if re.search(r"\b(?:qd|bid|tid|q\d+h|po|st)\b", s) and re.search(r"\d+\s*(?:mg|g|ml)", s):
        return True
    return False


def _clean_unit(unit: str) -> str:
    unit = unit or ""
    replacements = [
        ("mmolL1", "mmol/L"), ("mmoL1", "mmol/L"), ("mmoUL", "mmol/L"),
        ("mmolL", "mmol/L"), ("mmoL", "mmol/L"),
        ("g/L1", "g/L"), ("gL1", "g/L"), ("gL", "g/L"),
        ("UL1", "U/L"), ("UL", "U/L"),
        ("umoUL", "μmol/L"), ("umolL", "μmol/L"),
        ("ng/ml", "ng/mL"), ("pg/ml", "pg/mL"),
        ("ml/mim/1.73m21", "ml/min/1.73m2"),
        ("ml/min/1.73m21", "ml/min/1.73m2"),
        ("L1", "/L"), ("l1", "/L"),
    ]
    for src, dst in replacements:
        unit = unit.replace(src, dst)
    return unit
