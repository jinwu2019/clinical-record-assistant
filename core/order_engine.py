"""Turn pasted orders into progress-note treatment language.

The engine intentionally describes only treatments that appear in the pasted
orders.  It classifies parsed order lines and avoids overcalling routine
solvents such as normal saline or glucose as electrolyte/nutrition treatment.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, Iterable, List, Set, Tuple

from core.order_processor import OrderProcessor
from core.rule_loader import load_rule_file


@dataclass
class OrderCategory:
    key: str
    label: str
    phrase: str
    matched_keywords: List[str] = field(default_factory=list)
    matched_orders: List[str] = field(default_factory=list)


@dataclass
class OrderAnalysis:
    categories: List[OrderCategory] = field(default_factory=list)
    treatment_summary: str = ""
    parsed_count: int = 0
    unparsed_lines: List[str] = field(default_factory=list)
    parsed_orders: List[Dict[str, str]] = field(default_factory=list)


SUMMARY_ORDER = [
    "anti_tumor",
    "anti_infection",
    "antifungal",
    "stomach_protection",
    "analgesia",
    "antiemetic",
    "nutrition",
    "electrolyte",
    "hydration",
    "expectorant",
    "respiratory_support",
    "diuresis_dehydration",
    "circulation_support",
    "anticoagulation",
    "hemostasis",
    "glucocorticoid",
    "liver_protection",
    "bowel_regimen",
    "blood_product_transfusion",
    "oral_care",
    "glycemic_control",
    "cardiovascular_chronic",
    "neuro_psych",
    "tcm_decoction",
    "tcm_technique",
    "nursing_diet_monitoring",
]


CATEGORY_DEFS = {
    "anti_tumor": ("抗肿瘤及肿瘤辅助治疗", "抗肿瘤及肿瘤辅助治疗"),
    "anti_infection": ("抗感染", "抗感染"),
    "antifungal": ("抗真菌", "抗真菌"),
    "stomach_protection": ("护胃", "护胃抑酸"),
    "analgesia": ("止痛", "止痛"),
    "antiemetic": ("止吐", "止吐"),
    "nutrition": ("营养支持", "营养支持"),
    "electrolyte": ("纠正电解质紊乱", "纠正电解质紊乱"),
    "hydration": ("补液及维持静脉通路", "补液及维持静脉通路"),
    "expectorant": ("化痰祛痰", "化痰祛痰"),
    "respiratory_support": ("平喘改善呼吸道症状", "平喘改善呼吸道症状"),
    "diuresis_dehydration": ("脱水利尿", "脱水利尿"),
    "circulation_support": ("循环支持", "循环支持"),
    "anticoagulation": ("抗凝", "抗凝"),
    "hemostasis": ("止血及凝血功能支持", "止血及凝血功能支持"),
    "glucocorticoid": ("糖皮质激素抗炎减轻水肿", "糖皮质激素抗炎减轻水肿"),
    "liver_protection": ("保肝退黄", "保肝退黄"),
    "bowel_regimen": ("通便及胃肠功能调节", "通便及胃肠功能调节"),
    "blood_product_transfusion": ("输血及血制品支持", "输血及血制品支持"),
    "oral_care": ("口腔护理", "口腔护理"),
    "glycemic_control": ("血糖管理", "血糖管理"),
    "cardiovascular_chronic": ("基础心血管用药", "基础心血管用药"),
    "neuro_psych": ("神经精神类基础用药", "神经精神类基础用药"),
    "tcm_decoction": ("中医辨证治疗", "中医辨证及中成药治疗"),
    "tcm_technique": ("中医适宜技术", "中医适宜技术"),
    "nursing_diet_monitoring": ("护理、饮食及监测", "护理、饮食及监测"),
}


ORDER_CLASS_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    ("anti_infection", ("头孢", "哌拉西林", "他唑巴坦", "舒巴坦", "美罗培南", "亚胺培南", "西司他丁", "莫西沙星", "左氧", "阿奇霉素", "甲硝唑", "大蒜素", "抗感染", "抗生素")),
    ("antifungal", ("伏立康唑", "卡泊芬净", "氟康唑", "两性霉素", "抗真菌")),
    ("stomach_protection", ("奥美拉唑", "泮托拉唑", "雷贝拉唑", "兰索拉唑", "艾司奥美拉唑", "雷尼替丁", "法莫替丁", "西咪替丁", "铝碳酸镁", "护胃", "抑酸")),
    ("analgesia", ("吗啡", "羟考酮", "曲马多", "芬太尼", "布洛芬", "塞来昔布", "吲哚美辛", "哚美辛", "间苯三酚", "止痛", "镇痛")),
    ("antiemetic", ("昂丹司琼", "托烷司琼", "帕洛诺司琼", "甲氧氯普胺", "胃复安", "止吐")),
    ("nutrition", ("人血白蛋白", "白蛋白", "氨基酸", "脂肪乳", "多种维生素", "微量元素", "肠内营养", "肠外营养", "甲地孕酮", "营养支持")),
    ("electrolyte", ("氯化钾", "葡萄糖酸钙", "硫酸镁", "碳酸氢钠", "复方电解质", "补钾", "补钙", "补镁", "电解质")),
    ("hydration", ("氯化钠注射液", "葡萄糖注射液", "葡萄糖氯化钠", "乳酸钠林格", "复方电解质", "补液", "水化")),
    ("expectorant", ("氨溴索", "羧甲司坦", "乙酰半胱氨酸", "化痰", "祛痰")),
    ("respiratory_support", ("吸氧", "雾化", "布地奈德", "沙丁胺醇", "二羟丙茶碱", "尼可刹米", "洛贝林", "平喘", "呼吸支持")),
    ("diuresis_dehydration", ("甘露醇", "甘油果糖", "呋塞米", "托拉塞米", "螺内酯", "托伐普坦", "利尿", "脱水")),
    ("circulation_support", ("多巴胺", "间羟胺", "去甲肾上腺素", "升压", "循环支持")),
    ("anticoagulation", ("低分子肝素", "依诺肝素", "肝素钙", "利伐沙班", "华法林", "达比加群", "抗凝")),
    ("hemostasis", ("维生素K1", "氨甲环酸", "止血", "凝血")),
    ("glucocorticoid", ("地塞米松", "甲泼尼龙", "泼尼松", "氢化可的松")),
    ("liver_protection", ("谷胱甘肽", "甘草酸苷", "异甘草酸镁", "双环醇", "腺苷蛋氨酸", "熊去氧胆酸", "保肝", "退黄")),
    ("bowel_regimen", ("乳果糖", "开塞露", "聚乙二醇", "莫沙必利", "多潘立酮", "蒙脱石", "通便", "止泻")),
    ("blood_product_transfusion", ("备红细胞", "悬浮红细胞", "输注红细胞", "血小板", "血浆", "冷沉淀", "输血", "备血")),
    ("oral_care", ("西帕依固龈液", "含漱", "合漱", "口腔护理", "漱口")),
    ("glycemic_control", ("胰岛素", "二甲双胍", "阿卡波糖", "格列", "降糖", "血糖")),
    ("cardiovascular_chronic", ("缬沙坦", "氨氯地平", "比索洛尔", "美托洛尔", "普伐他汀", "阿托伐他汀", "瑞舒伐他汀", "阿司匹林", "氯吡格雷", "降压", "调脂", "抗血小板")),
    ("neuro_psych", ("艾司西酞普兰", "丙戊酸钠", "地西泮", "劳拉西泮", "镇静", "抗癫痫", "抗抑郁")),
    ("anti_tumor", ("奥沙利铂", "卡培他滨", "顺铂", "紫杉醇", "贝伐珠单抗", "替雷利珠单抗", "帕博利珠单抗", "靶向", "免疫治疗", "化疗")),
    ("tcm_decoction", ("中药汤剂", "中药颗粒", "汤剂", "康艾", "消癌平", "通关藤", "清开灵", "归脾合剂", "参麦", "参附", "艾迪", "华蟾素")),
    ("tcm_technique", ("针灸", "艾灸", "穴位贴敷", "耳穴", "中药封包", "拔罐", "中药熏洗", "中药塌渍")),
    ("nursing_diet_monitoring", ("护理", "饮食", "生命体征", "监测", "记出入量", "出入量", "禁食", "流质", "半流质", "低盐", "卧床")),
]


SOLVENT_ONLY_RE = re.compile(r"^(?:氯化钠注射液|葡萄糖注射液|葡萄糖氯化钠注射液|灭菌注射用水|NS|GS|GNS)\b", re.I)


class OrderEngine:
    def __init__(self):
        self.rules = load_rule_file("order_rules.json")
        self.processor = OrderProcessor()

    def analyze(self, text: str) -> OrderAnalysis:
        text = text or ""
        raw_parts = self.processor._split_orders(text)
        parsed = self.processor.parse_orders_structured(text)
        category_hits: Dict[str, Dict[str, Set[str]]] = {}
        unknown_parsed: List[str] = []

        for order in parsed:
            keys = self._classify_order(order.drug, order.clinical_use, order.raw)
            if not keys and self._should_flag_unknown_order(order.drug, order.raw):
                unknown_parsed.append(order.raw)
            for key in keys:
                label, phrase = CATEGORY_DEFS[key]
                bucket = category_hits.setdefault(key, {"keywords": set(), "orders": set()})
                bucket["orders"].add(self._short_order_name(order.drug))
                bucket["keywords"].update(self._matched_terms_for_key(key, order.drug, order.clinical_use, order.raw))

        # Keep non-drug orders such as nursing, diet, oxygen, acupuncture or monitoring.
        for raw in raw_parts:
            if not raw.strip():
                continue
            for key in self._classify_raw_order(raw):
                category_hits.setdefault(key, {"keywords": set(), "orders": set()})
                category_hits[key]["orders"].add(self._short_raw_name(raw))
                category_hits[key]["keywords"].update(self._matched_terms_for_key(key, raw, "", raw))

        categories = []
        for key in SUMMARY_ORDER:
            if key not in category_hits:
                continue
            label, phrase = CATEGORY_DEFS[key]
            categories.append(OrderCategory(
                key=key,
                label=label,
                phrase=phrase,
                matched_keywords=sorted(category_hits[key]["keywords"]),
                matched_orders=self._sorted_names(category_hits[key]["orders"]),
            ))

        unparsed = self._unparsed_lines(raw_parts, parsed)
        for raw in unknown_parsed:
            if raw not in unparsed:
                unparsed.append(raw)
        unparsed = unparsed[:10]
        return OrderAnalysis(
            categories=categories,
            treatment_summary=self._summary(categories, unparsed),
            parsed_count=len(parsed),
            unparsed_lines=unparsed,
            parsed_orders=[{
                "drug": o.drug,
                "dose": o.dose,
                "freq": o.freq,
                "route": o.route,
                "clinical_use": o.clinical_use,
                "raw": o.raw,
            } for o in parsed],
        )

    def _classify_order(self, drug: str, clinical_use: str, raw: str) -> List[str]:
        combined = " ".join([drug or "", clinical_use or "", raw or ""])
        keys = []
        for key, terms in ORDER_CLASS_RULES:
            if key == "hydration" and self._is_small_flush(raw, drug):
                continue
            if key == "hydration" and self._is_ready_to_use_antimicrobial_solution(drug, raw):
                continue
            if key == "electrolyte" and self._is_plain_solvent(drug, raw):
                continue
            if key == "nutrition" and self._is_plain_glucose(drug, raw):
                continue
            if key == "tcm_decoction" and self._is_external_tcm_technique(raw, drug):
                continue
            if any(term and term in combined for term in terms):
                keys.append(key)
        return self._dedupe_keep_order(keys)

    def _classify_raw_order(self, raw: str) -> List[str]:
        compact = re.sub(r"\s+", "", raw or "")
        keys = []
        if any(term in compact for term in ("吸氧", "雾化", "监测血氧", "二羟丙茶碱", "尼可刹米", "洛贝林")):
            keys.append("respiratory_support")
        if any(term in compact for term in ("针灸", "艾灸", "穴位贴敷", "耳穴", "中药封包", "拔罐", "中药熏洗", "中药塌渍")):
            keys.append("tcm_technique")
        if any(term in compact for term in ("护理", "饮食", "生命体征", "监测", "出入量", "禁食", "流质", "半流质", "低盐", "卧床")):
            keys.append("nursing_diet_monitoring")
        return keys

    def _matched_terms_for_key(self, key: str, drug: str, clinical_use: str, raw: str) -> Set[str]:
        combined = " ".join([drug or "", clinical_use or "", raw or ""])
        terms = set()
        for rule_key, rule_terms in ORDER_CLASS_RULES:
            if rule_key == key:
                for term in rule_terms:
                    if term and term in combined:
                        terms.add(term)
                break
        return terms

    def _summary(self, categories: List[OrderCategory], unparsed: List[str]) -> str:
        if not categories:
            if unparsed:
                return "治疗上暂未从已粘贴医嘱中识别出明确治疗类别，原始医嘱已保留，需人工确认。"
            return "治疗上暂未从已粘贴医嘱中识别出明确治疗类别，需结合原始医嘱人工确认。"
        segments = []
        for category in categories:
            detail = "、".join(category.matched_orders[:6])
            if len(category.matched_orders) > 6:
                detail += "等"
            if detail:
                segments.append("{0}（{1}）".format(category.phrase, detail))
            else:
                segments.append(category.phrase)
        joined = "、".join(segments)
        tail = "；另有部分医嘱需人工确认" if unparsed else ""
        return "治疗上根据已粘贴医嘱予以{0}等处理，密切观察患者症状变化及相关检验指标{1}。".format(joined, tail)

    def _unparsed_lines(self, raw_parts: List[str], parsed: Iterable) -> List[str]:
        parsed_raw = {getattr(item, "raw", "").strip() for item in parsed}
        unparsed = []
        for raw in raw_parts:
            raw = raw.strip()
            if not raw or raw in parsed_raw:
                continue
            if self._classify_raw_order(raw):
                continue
            # Short solvent/flushing fragments are not useful as warnings.
            if self._is_small_flush(raw, raw):
                continue
            if len(raw) >= 4:
                unparsed.append(raw)
        return unparsed[:10]

    @staticmethod
    def _short_order_name(drug: str) -> str:
        name = re.sub(r"[（(][^）)]*[）)]", "", drug or "").strip()
        name = re.sub(r"\s+\d+.*$", "", name).strip()
        name = re.sub(r"^(?:盐酸|硫酸|富马酸|醋酸|重酒石酸|注射用)", "", name).strip()
        name = re.sub(r"(?:注射液|片|胶囊|颗粒|混悬液|口服液|合剂|栓|缓释片|肠溶片)$", "", name).strip()
        if " + " in name:
            parts = []
            for p in name.split(" + "):
                p = p.strip()
                if not SOLVENT_ONLY_RE.search(p):
                    parts.append(OrderEngine._short_order_name(p))
            name = "、".join(p for p in parts if p) or name
        return name or drug or ""

    @staticmethod
    def _short_raw_name(raw: str) -> str:
        text = re.sub(r"[（(][^）)]*[）)]", "", raw or "")
        text = re.sub(r"\d+(?:\.\d+)?\s*(?:mg|g|ml|mL|U|IU|万U).*", "", text, flags=re.I)
        text = re.sub(r"\s+", "", text).strip("；;，,。")
        return text[:18] or raw.strip()[:18]

    @staticmethod
    def _sorted_names(names: Set[str]) -> List[str]:
        cleaned = []
        seen = set()
        for name in names:
            name = (name or "").strip()
            if not name or name in seen:
                continue
            seen.add(name)
            cleaned.append(name)
        return sorted(cleaned, key=lambda x: (len(x), x))

    @staticmethod
    def _dedupe_keep_order(keys: List[str]) -> List[str]:
        result = []
        seen = set()
        for key in keys:
            if key not in seen:
                seen.add(key)
                result.append(key)
        return result

    @staticmethod
    def _is_plain_solvent(drug: str, raw: str) -> bool:
        combined = (drug or "") + " " + (raw or "")
        if any(term in combined for term in ("氯化钾", "葡萄糖酸钙", "硫酸镁", "碳酸氢钠", "复方电解质")):
            return False
        return bool(SOLVENT_ONLY_RE.search(drug or "") or re.search(r"氯化钠注射液|葡萄糖注射液", combined))

    @staticmethod
    def _is_plain_glucose(drug: str, raw: str) -> bool:
        combined = (drug or "") + " " + (raw or "")
        if any(term in combined for term in ("氨基酸", "脂肪乳", "多种维生素", "肠内营养", "甲地孕酮")):
            return False
        return "葡萄糖注射液" in combined or "葡萄糖氯化钠" in combined

    @staticmethod
    def _is_small_flush(raw: str, drug: str) -> bool:
        combined = (raw or "") + " " + (drug or "")
        if any(term in combined for term in ("头孢", "雷尼替丁", "氨溴索", "地塞米松", "多巴胺", "间羟胺", "葡萄糖酸钙", "维生素K")):
            return False
        return bool(re.search(r"(氯化钠注射液|葡萄糖注射液).{0,20}(10|20|40|44)\s*ml.{0,12}(静推|冲管|封管)", combined, flags=re.I))

    @staticmethod
    def _is_ready_to_use_antimicrobial_solution(drug: str, raw: str) -> bool:
        combined = (drug or "") + " " + (raw or "")
        return bool(
            any(term in combined for term in ("莫西沙星氯化钠", "左氧氟沙星氯化钠", "亚胺培南西司他丁钠/氯化钠"))
            or ("氯化钠注射液" in combined and any(term in combined for term in ("莫西沙星", "左氧氟沙星", "亚胺培南", "西司他丁")))
        )

    @staticmethod
    def _is_external_tcm_technique(raw: str, drug: str) -> bool:
        combined = (raw or "") + " " + (drug or "")
        return any(term in combined for term in ("中药封包", "中药熏洗", "中药塌渍", "穴位贴敷"))

    def _should_flag_unknown_order(self, drug: str, raw: str) -> bool:
        if self._is_small_flush(raw, drug):
            return False
        if self._is_plain_solvent(drug, raw) or self._is_plain_glucose(drug, raw):
            return False
        text = (raw or drug or "").strip()
        if not text:
            return False
        return len(text) >= 4
