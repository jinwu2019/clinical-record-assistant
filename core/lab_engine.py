"""Lab summarizer for progress-note language."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from core.lab_parser import LabParser, ParsedLabItem


@dataclass
class LabAnalysis:
    items: List[ParsedLabItem] = field(default_factory=list)
    abnormal_items: List[ParsedLabItem] = field(default_factory=list)
    unparsed_lines: List[str] = field(default_factory=list)
    abnormal_summary: str = ""
    system_summary: str = ""
    trend_summary: str = ""
    clinical_summary: str = ""


class LabEngine:
    def __init__(self):
        self.parser = LabParser()

    def analyze(self, text: str) -> LabAnalysis:
        items, unparsed = self.parser.parse(text or "")
        abnormal = [it for it in items if it.status != "normal"]
        clinical = self._clinical_summary(items, abnormal)
        return LabAnalysis(
            items=items,
            abnormal_items=abnormal,
            unparsed_lines=unparsed,
            abnormal_summary=self._abnormal_summary(abnormal, clinical),
            system_summary=self._system_summary(abnormal),
            trend_summary=self._trend_summary(items),
            clinical_summary=clinical,
        )

    def _abnormal_summary(self, items: List[ParsedLabItem], clinical_summary: str = "") -> str:
        if not items:
            return "辅助检查暂未见明确异常，需结合原始报告及患者情况综合判断。"
        if clinical_summary:
            text = "辅助检查提示：{0}".format(clinical_summary)
            uncertain_count = len([it for it in items if it.uncertain])
            if uncertain_count:
                text += " 另有{0}项异常未能稳定匹配到规则库，已保留原文，需人工确认。".format(uncertain_count)
            return text
        phrases = []
        seen = set()
        for it in items:
            if it.uncertain:
                continue
            key = (it.canonical_name, it.status)
            if key in seen:
                continue
            seen.add(key)
            phrases.append(_phrase_for_item(it))
        uncertain_count = len([it for it in items if it.uncertain])
        if phrases:
            text = "辅助检查提示{0}。".format("；".join(phrases))
        else:
            text = "辅助检查提示存在异常项目，但部分项目需人工核对原始报告。"
        if clinical_summary:
            text += " 综合分析：{0}".format(clinical_summary)
        if uncertain_count:
            text += " 另有{0}项异常未能稳定匹配到规则库，已保留原文，需人工确认。".format(uncertain_count)
        return text

    def _system_summary(self, items: List[ParsedLabItem]) -> str:
        groups: Dict[str, List[str]] = {}
        for it in items:
            groups.setdefault(it.group or "其他", []).append(it.canonical_name)
        if not groups:
            return ""
        parts = []
        for group, names in groups.items():
            uniq = []
            for n in names:
                if n not in uniq:
                    uniq.append(n)
            parts.append("{0}：{1}".format(group, "、".join(uniq[:8])))
        return "；".join(parts)

    def _trend_summary(self, items: List[ParsedLabItem]) -> str:
        grouped: Dict[str, List[ParsedLabItem]] = {}
        for it in items:
            if not it.date:
                continue
            grouped.setdefault(it.canonical_name, []).append(it)
        trends = []
        for name, values in grouped.items():
            by_date: Dict[str, ParsedLabItem] = {}
            for it in values:
                by_date[it.date] = it
            values = [by_date[d] for d in sorted(by_date)]
            if len(values) < 2:
                continue
            nums = [v.value for v in values]
            first = nums[0]
            last = nums[-1]
            inc = all(nums[i] <= nums[i + 1] for i in range(len(nums) - 1))
            dec = all(nums[i] >= nums[i + 1] for i in range(len(nums) - 1))
            if inc and last > first:
                direction = "连续升高"
            elif dec and last < first:
                direction = "连续下降"
            elif last > first:
                direction = "总体升高，期间有波动"
            elif last < first:
                direction = "总体下降，期间有波动"
            else:
                direction = "总体基本持平"
            if all(v.status != "normal" for v in values):
                direction += "，持续异常"
            elif values[-1].status != "normal":
                direction += "，末次仍异常"
            first_text = _fmt_item(values[0], name)
            last_text = _fmt_item(values[-1], name)
            first_date = values[0].date or "初次"
            last_date = values[-1].date or "末次"
            trends.append("{0}{1}（{2}{3}至{4}{5}）".format(
                name, direction, first_date, first_text, last_date, last_text
            ))
        if not trends:
            return ""
        return "动态复查提示{0}。".format("，".join(trends[:8]))

    def _clinical_summary(self, items: List[ParsedLabItem], abnormal: List[ParsedLabItem]) -> str:
        if not abnormal:
            return ""
        latest = _latest_map(items)
        parts = []
        for builder in (
            _nutrition_interpretation,
            _pancreas_interpretation,
            _liver_interpretation,
            _inflammation_urine_interpretation,
            _marrow_suppression_interpretation,
            _anemia_interpretation,
            _coagulation_interpretation,
            _renal_electrolyte_interpretation,
            _cardiac_interpretation,
            _tumor_marker_interpretation,
        ):
            part = builder(latest)
            if part:
                parts.append(part)
        return "；".join(parts) + ("。" if parts else "")


def _phrase_for_item(it: ParsedLabItem) -> str:
    name = it.canonical_name
    low = it.status == "low"
    high = it.status == "high"
    if name == "血红蛋白" and low:
        return "血红蛋白降低，考虑存在贫血"
    if name == "白蛋白" and low:
        return "白蛋白降低，提示营养状态欠佳"
    if name == "钾" and low:
        return "血钾降低，提示低钾血症"
    if name == "钾" and high:
        return "血钾升高，需警惕高钾血症"
    if name == "钠" and low:
        return "血钠降低，提示低钠血症"
    if name == "C反应蛋白" and high:
        return "C反应蛋白升高，提示炎症反应，需结合症状、体征及感染相关检查综合判断"
    if name == "降钙素原" and high:
        return "降钙素原升高，提示细菌感染可能，需结合病原学检查综合判断"
    if name == "血清淀粉样蛋白A" and high:
        return "血清淀粉样蛋白A升高，提示炎症反应"
    if name in ("癌胚抗原", "CEA") and high:
        return "CEA升高，需结合肿瘤病史及相关检查综合判断"
    if name == "D-二聚体" and high:
        return "D-二聚体升高，提示凝血纤溶活化，需结合血栓及感染等风险综合判断"
    if name == "纤维蛋白原降解产物" and high:
        return "纤维蛋白原降解产物升高，提示纤溶相关指标异常"
    if name in ("淀粉酶", "脂肪酶") and high:
        return "{0}升高，需结合腹部症状及胰腺相关情况综合判断".format(name)
    if name == "胆碱酯酶" and low:
        return "胆碱酯酶降低，提示肝合成功能或营养状态欠佳可能"
    if name in ("尿白细胞酯酶", "尿亚硝酸盐") and it.status != "normal":
        return "{0}阳性，提示尿路感染可能，需结合尿沉渣及培养结果判断".format(name)
    if name in ("尿白细胞", "尿红细胞", "尿微量白蛋白") and it.status != "normal":
        return "{0}升高，需结合尿沉渣、尿培养及肾功能综合判断".format(name)
    if name in ("尿蛋白", "尿隐血") and it.status != "normal":
        return "{0}阳性，需结合尿沉渣及肾功能综合判断".format(name)
    if "胆红素" in name and high:
        return "{0}升高，提示胆红素代谢异常".format(name)
    if it.group == "肝功能" and high:
        return "{0}升高，提示肝功能异常".format(name)
    if it.group == "肾功能" and high:
        return "{0}升高，提示肾功能异常".format(name)
    if high:
        return "{0}升高，需结合临床综合判断".format(name)
    if low:
        return "{0}降低，需结合临床综合判断".format(name)
    return "{0}异常，需人工确认".format(name)


def _latest_map(items: List[ParsedLabItem]) -> Dict[str, ParsedLabItem]:
    latest: Dict[str, ParsedLabItem] = {}
    for it in items:
        if not it.canonical_name or it.uncertain:
            continue
        latest[it.canonical_name] = it
    return latest


def _get(items: Dict[str, ParsedLabItem], *names: str) -> Optional[ParsedLabItem]:
    for name in names:
        if items.get(name):
            return items[name]
    return None


def _fmt_item(it: ParsedLabItem, label: str = "") -> str:
    unit = it.unit or ""
    value = "%g" % it.value if isinstance(it.value, float) else str(it.value)
    return "{0}{1}{2}".format(label or it.canonical_name, value, unit)


def _is_high(it: Optional[ParsedLabItem]) -> bool:
    return bool(it and it.status == "high")


def _is_low(it: Optional[ParsedLabItem]) -> bool:
    return bool(it and it.status == "low")


def _is_abnormal(it: Optional[ParsedLabItem]) -> bool:
    return bool(it and it.status != "normal")


def _nutrition_interpretation(items: Dict[str, ParsedLabItem]) -> str:
    alb = _get(items, "白蛋白")
    tp = _get(items, "总蛋白")
    che = _get(items, "胆碱酯酶")
    urine_protein = _get(items, "尿蛋白")
    if not (_is_low(alb) or _is_low(tp) or _is_low(che)):
        return ""
    clues = []
    if _is_low(alb):
        degree = "明显降低" if alb.value < 30 else "降低"
        clues.append("{0}{1}".format(_fmt_item(alb, "白蛋白"), degree))
    if _is_low(tp):
        clues.append("{0}降低".format(_fmt_item(tp, "总蛋白")))
    if _is_low(che):
        clues.append("{0}降低".format(_fmt_item(che, "胆碱酯酶")))
    reason = "提示低蛋白血症及营养状态欠佳，需结合肝合成功能下降、肿瘤/感染消耗、摄入不足或蛋白丢失等因素"
    if _is_abnormal(urine_protein):
        reason += "；尿蛋白阳性，需同时关注肾性蛋白丢失"
    return "{0}，{1}，建议结合进食情况、体重变化、肝功能、尿蛋白/腹水情况评估，动态复查白蛋白、总蛋白及营养相关指标".format(
        "、".join(clues), reason
    )


def _pancreas_interpretation(items: Dict[str, ParsedLabItem]) -> str:
    amy = _get(items, "淀粉酶")
    lip = _get(items, "脂肪酶")
    urine_amy = _get(items, "尿淀粉酶")
    if not (_is_high(amy) or _is_high(lip)):
        return ""
    clues = []
    if _is_high(amy):
        clues.append("{0}升高".format(_fmt_item(amy, "血淀粉酶")))
    if _is_high(lip):
        clues.append("{0}升高".format(_fmt_item(lip, "脂肪酶")))
    if _is_high(amy) and _is_high(lip):
        judgment = "血淀粉酶与脂肪酶同时升高，需警惕胰腺损伤或急性胰腺炎可能"
    elif _is_high(amy) and lip:
        judgment = "血淀粉酶升高但脂肪酶未见同步升高，胰腺炎证据不足，仍需结合腹痛、腹胀、恶心呕吐及影像学判断"
    elif _is_high(amy):
        judgment = "血淀粉酶升高，需进一步结合脂肪酶、尿淀粉酶及腹部症状判断"
    else:
        judgment = "脂肪酶升高，需结合血淀粉酶、尿淀粉酶及腹部影像判断胰腺相关病变"
    if urine_amy is None:
        urine_note = "本次未见尿淀粉酶，建议补查尿淀粉酶，并动态复查血淀粉酶、脂肪酶"
    elif _is_high(urine_amy):
        urine_note = "尿淀粉酶亦升高，支持胰腺相关酶学异常"
    else:
        urine_note = "尿淀粉酶未见明显升高，需结合动态变化综合判断"
    return "{0}，{1}；{2}，必要时完善腹部超声或CT".format("、".join(clues), judgment, urine_note)


def _liver_interpretation(items: Dict[str, ParsedLabItem]) -> str:
    alt = _get(items, "丙氨酸氨基转移酶")
    ast = _get(items, "天门冬氨酸氨基转移酶")
    alp = _get(items, "碱性磷酸酶")
    ggt = _get(items, "谷氨酰转肽酶")
    tbil = _get(items, "总胆红素")
    dbil = _get(items, "直接胆红素")
    ibil = _get(items, "间接胆红素")
    liver_abn = [_is_high(x) for x in (alt, ast, alp, ggt, tbil, dbil, ibil)]
    if not any(liver_abn):
        return ""
    clues = []
    if _is_high(alt):
        clues.append("{0}升高".format(_fmt_item(alt, "ALT")))
    if _is_high(ast):
        clues.append("{0}升高".format(_fmt_item(ast, "AST")))
    if _is_high(alp):
        clues.append("{0}升高".format(_fmt_item(alp, "ALP")))
    if _is_high(ggt):
        clues.append("{0}升高".format(_fmt_item(ggt, "GGT")))
    if _is_high(tbil):
        clues.append("{0}升高".format(_fmt_item(tbil, "总胆红素")))
    if _is_high(dbil):
        clues.append("{0}升高".format(_fmt_item(dbil, "直接胆红素")))
    if _is_high(ast) and alt and not _is_high(alt):
        clues.append("ALT未见明显升高")
    if (_is_high(alt) or _is_high(ast)) and ggt and not _is_high(ggt):
        clues.append("GGT未见明显升高")
    pattern = "转氨酶异常" if (_is_high(alt) or _is_high(ast)) else "胆汁淤积或胆红素代谢异常"
    if (_is_high(alp) or _is_high(ggt)) and (_is_high(tbil) or _is_high(dbil)):
        pattern = "胆汁淤积/胆道梗阻相关模式可能"
    if tbil is None and dbil is None:
        bili_note = "本次未见总胆红素及直接胆红素结果，建议补查胆红素分型"
    elif not (_is_high(tbil) or _is_high(dbil)):
        bili_note = "胆红素未见同步升高，暂不支持明显黄疸"
    else:
        bili_note = "需结合胆红素分型判断肝细胞性、胆汁淤积性或梗阻性因素"
    return "{0}，考虑{1}；{2}，需结合药物性肝损伤、近期用药、抗肿瘤治疗（化疗、靶向、免疫治疗）、感染/脓毒症、脂肪肝、病毒性肝炎、胆道梗阻或肿瘤进展等鉴别，建议动态复查肝功能，必要时完善肝胆胰脾超声或CT及病毒性肝炎标志物".format(
        "、".join(clues), pattern, bili_note
    )


def _inflammation_urine_interpretation(items: Dict[str, ParsedLabItem]) -> str:
    crp = _get(items, "C反应蛋白")
    pct = _get(items, "降钙素原")
    saa = _get(items, "血清淀粉样蛋白A")
    leu = _get(items, "尿白细胞酯酶")
    nit = _get(items, "尿亚硝酸盐")
    protein = _get(items, "尿蛋白")
    occult = _get(items, "尿隐血")
    urine_wbc = _get(items, "尿白细胞")
    urine_rbc = _get(items, "尿红细胞")
    micro_alb = _get(items, "尿微量白蛋白")
    if not any(_is_abnormal(x) for x in (crp, pct, saa, leu, nit, protein, occult, urine_wbc, urine_rbc, micro_alb)):
        return ""
    clues = []
    if _is_high(crp):
        clues.append("{0}升高".format(_fmt_item(crp, "CRP")))
    pct_note = ""
    if pct:
        if _is_high(pct):
            clues.append("{0}升高".format(_fmt_item(pct, "PCT")))
        elif pct.value < 0.5:
            pct_note = "PCT未明显升高"
    if _is_high(saa):
        clues.append("{0}升高".format(_fmt_item(saa, "SAA")))
    urine_clues = [x for x in (leu, nit, protein, occult, urine_wbc, urine_rbc, micro_alb) if _is_abnormal(x)]
    if urine_clues:
        clues.append("尿白细胞酯酶、亚硝酸盐阳性，尿白细胞/尿红细胞及尿蛋白异常")
    if urine_clues and (_is_abnormal(leu) or _is_abnormal(nit) or _is_abnormal(urine_wbc)):
        judgment = "炎症指标异常合并尿检感染线索，需考虑尿路感染可能"
        advice = "建议结合尿沉渣白细胞、尿培养及药敏、体温和泌尿系症状判断抗感染方案"
    else:
        judgment = "提示炎症反应，需结合症状、体征、影像学及病原学检查寻找感染或肿瘤相关炎症来源"
        advice = "必要时完善血培养、尿培养、痰培养或相关部位培养"
    prefix = "、".join(clues)
    if pct_note:
        prefix = "{0}，{1}".format(prefix, pct_note) if prefix else pct_note
    return "{0}，{1}；{2}".format(prefix, judgment, advice)


def _anemia_interpretation(items: Dict[str, ParsedLabItem]) -> str:
    hb = _get(items, "血红蛋白")
    rbc = _get(items, "红细胞计数")
    mcv = _get(items, "平均红细胞体积")
    mch = _get(items, "平均红细胞血红蛋白含量")
    rdw = _get(items, "红细胞分布宽度CV")
    if not _is_low(hb):
        return ""
    degree = "重度" if hb.value < 60 else ("中度" if hb.value < 90 else "轻度")
    morphology = ""
    if _is_low(mcv) or _is_low(mch) or _is_high(rdw):
        morphology = "，红细胞指数提示小细胞低色素或红细胞大小不均，需注意缺铁性贫血、慢性失血或肿瘤相关贫血"
    elif _is_low(rbc):
        morphology = "，红细胞计数同步降低，支持贫血改变"
    return "{0}降低，考虑{1}贫血{2}，建议结合网织红细胞、铁蛋白/转铁蛋白饱和度、叶酸B12、便潜血及肿瘤出血风险评估，必要时动态复查血常规".format(
        _fmt_item(hb, "血红蛋白"), degree, morphology
    )


def _marrow_suppression_interpretation(items: Dict[str, ParsedLabItem]) -> str:
    wbc = _get(items, "白细胞计数")
    neut = _get(items, "中性粒细胞绝对值")
    plt = _get(items, "血小板计数")
    if not any(_is_low(x) for x in (wbc, neut, plt)):
        return ""
    clues = []
    if _is_low(wbc):
        degree = "明显降低" if wbc.value < 2.0 else "降低"
        clues.append("{0}{1}".format(_fmt_item(wbc, "白细胞"), degree))
    if _is_low(neut):
        degree = "明显降低" if neut.value < 1.0 else "降低"
        clues.append("{0}{1}".format(_fmt_item(neut, "中性粒细胞"), degree))
    if _is_low(plt):
        degree = "明显降低" if plt.value < 80 else "降低"
        clues.append("{0}{1}".format(_fmt_item(plt, "血小板"), degree))
    risks = []
    if _is_low(wbc) or _is_low(neut):
        risks.append("感染风险增加")
    if _is_low(plt):
        risks.append("出血风险增加")
    return "{0}，需考虑化疗后骨髓抑制、肿瘤消耗、感染或药物相关影响，{1}，建议结合发热情况、感染灶、出血表现及既往化疗时间，动态复查血常规，必要时评估升白、升血小板或输血/输注血小板指征".format(
        "、".join(clues), "、".join(risks) if risks else "需密切观察"
    )


def _coagulation_interpretation(items: Dict[str, ParsedLabItem]) -> str:
    pt = _get(items, "凝血酶原时间")
    fib = _get(items, "纤维蛋白原")
    fdp = _get(items, "纤维蛋白原降解产物")
    dd = _get(items, "D-二聚体")
    at = _get(items, "抗凝血酶")
    if not any(_is_abnormal(x) for x in (pt, fib, fdp, dd, at)):
        return ""
    clues = []
    for it, label in ((pt, "PT"), (fib, "纤维蛋白原"), (fdp, "FDP"), (dd, "D-二聚体"), (at, "抗凝血酶")):
        if _is_abnormal(it):
            direction = "升高" if it.status == "high" else ("降低" if it.status == "low" else "异常")
            clues.append("{0}{1}".format(_fmt_item(it, label), direction))
    if not clues:
        return ""
    return "{0}，提示凝血纤溶系统活化，肿瘤、感染、卧床或血栓形成均需鉴别；建议结合出血/血栓表现、血小板及凝血指标动态变化，必要时完善下肢静脉彩超或肺栓塞相关评估".format("、".join(clues))


def _renal_electrolyte_interpretation(items: Dict[str, ParsedLabItem]) -> str:
    bun = _get(items, "尿素")
    cr = _get(items, "肌酐")
    egfr = _get(items, "肾小球滤过率")
    k = _get(items, "钾")
    na = _get(items, "钠")
    cl = _get(items, "氯")
    ca = _get(items, "钙")
    if not any(_is_abnormal(x) for x in (bun, cr, egfr, k, na, cl, ca)):
        return ""
    parts = []
    if _is_high(bun) and not _is_high(cr):
        parts.append("{0}升高而肌酐未见同步升高，需考虑摄入不足、脱水、消化道出血、高分解代谢或蛋白负荷等肾前性因素".format(_fmt_item(bun, "尿素")))
    elif _is_high(bun) or _is_high(cr):
        vals = [x for x in (_fmt_item(bun, "尿素") if bun else "", _fmt_item(cr, "肌酐") if cr else "") if x]
        parts.append("{0}异常，提示肾功能受累，需结合尿量、出入量、用药及基础肾功能判断".format("、".join(vals)))
    electrolyte = []
    for it, label in ((k, "钾"), (na, "钠"), (cl, "氯"), (ca, "钙")):
        if _is_abnormal(it):
            direction = "升高" if it.status == "high" else "降低"
            item_text = "{0}{1}".format(_fmt_item(it, "血" + label if label in ("钾", "钠", "钙") else label), direction)
            if label == "钾" and it.status == "low":
                item_text += "，提示低钾血症"
            elif label == "钾" and it.status == "high":
                item_text += "，需警惕高钾血症"
            elif label == "钙" and it.status == "low" and _is_low(_get(items, "白蛋白")):
                item_text += "，白蛋白明显降低时需校正血钙或查离子钙"
            electrolyte.append(item_text)
    if electrolyte:
        parts.append("{0}，需结合补液、利尿、营养状态、白蛋白水平及酸碱平衡动态调整".format("、".join(electrolyte)))
    if egfr and _is_low(egfr) and egfr.value < 60:
        parts.append("{0}降低，提示肾小球滤过功能下降".format(_fmt_item(egfr, "eGFR")))
    return "；".join(parts)


def _cardiac_interpretation(items: Dict[str, ParsedLabItem]) -> str:
    myo = _get(items, "肌红蛋白")
    ckmb = _get(items, "肌酸激酶同工酶")
    tni = _get(items, "肌钙蛋白I")
    bnp = _get(items, "B型利钠肽", "NT-proBNP")
    if not any(_is_abnormal(x) for x in (myo, ckmb, tni, bnp)):
        return ""
    if _is_high(tni) or _is_high(ckmb):
        return "心肌损伤标志物异常，需结合胸闷胸痛、心电图、心脏超声及动态心肌酶谱排除急性冠脉综合征或心肌损伤"
    if _is_high(myo) and (myo.value >= 140 or not (tni and ckmb)):
        return "{0}升高，但肌钙蛋白/CK-MB若未同步升高则特异性不足，需结合肾功能、肌肉损伤、胸痛胸闷及心电图动态复查".format(_fmt_item(myo, "肌红蛋白"))
    if _is_high(bnp):
        return "{0}升高，提示心脏负荷增加或心功能不全可能，需结合呼吸困难、水肿、心脏超声及容量状态评估".format(_fmt_item(bnp))
    return ""


def _tumor_marker_interpretation(items: Dict[str, ParsedLabItem]) -> str:
    markers = []
    for name, label in (
        ("癌胚抗原", "CEA"),
        ("糖类抗原199", "CA19-9"),
        ("糖类抗原125", "CA125"),
        ("甲胎蛋白", "AFP"),
    ):
        it = _get(items, name)
        if _is_high(it):
            markers.append("{0}升高".format(_fmt_item(it, label)))
    if not markers:
        return ""
    return "{0}，需结合原发肿瘤类型、影像学、治疗阶段及既往动态变化综合判断，不宜仅凭单次数值判断进展".format("、".join(markers))
