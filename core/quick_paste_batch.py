"""Fifty-scenario quick-paste acceptance batch.

This module tests the paste splitter itself from a clinician workflow angle:
history, daily condition, labs, orders, formulas, and mixed HIS/OCR blocks.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from typing import Dict, List

from core.export_word import export_text_to_docx, export_text_to_txt
from core.quick_input import QuickSections, split_quick_input


FIELDS = ["history", "labs", "orders", "formula", "daily"]


@dataclass
class QuickPasteScenario:
    scenario_id: str
    title: str
    text: str
    expected: Dict[str, List[str]]
    forbidden: Dict[str, List[str]] = field(default_factory=dict)
    clinical_note: str = ""


def build_quick_paste_scenarios() -> List[QuickPasteScenario]:
    s: List[QuickPasteScenario] = []
    add = s.append

    # History/admission snippets.
    add(_sc("Q01", "胃癌术后入院病史", "主诉：胃癌术后乏力、纳差1月。\n现病史：患者胃癌术后，近1月乏力、纳差、腹胀，为进一步中西医结合治疗入院。\n舌淡，苔薄白，脉细弱。\n西医诊断：胃恶性肿瘤术后；低蛋白血症。", {"history": ["主诉", "胃癌术后", "西医诊断"]}))
    add(_sc("Q02", "肺癌咳嗽发热病史", "主诉：肺癌治疗后发热、咳嗽3天。\n现病史：患者肺恶性肿瘤化疗后，3天前出现发热、咳嗽咳痰，伴乏力纳差。\n既往史：高血压病史10年。", {"history": ["肺恶性肿瘤", "既往史"]}))
    add(_sc("Q03", "乳腺癌骨转移癌痛病史", "主诉：乳腺癌骨转移疼痛加重5天；现病史：腰背部疼痛，夜间明显，影响睡眠，拟调整镇痛治疗入院。", {"history": ["乳腺癌骨转移", "疼痛"]}))
    add(_sc("Q04", "结肠癌化疗后骨髓抑制病史", "现病史：结肠癌术后第6周期化疗后乏力明显，无寒战发热，外院提示白细胞减少，来院进一步处理。", {"history": ["结肠癌术后", "白细胞减少"]}))
    add(_sc("Q05", "肝癌黄疸病史", "主诉：肝癌治疗后皮肤巩膜黄染1周。\n现病史：伴尿黄、纳差，无明显腹痛，需评估肝功能异常原因。", {"history": ["皮肤巩膜黄染", "肝功能异常"]}))
    add(_sc("Q06", "胰腺癌腹痛病史", "主诉：胰腺癌腹痛、腹胀2天。现病史：伴恶心、纳差，需排查胰腺炎、肠梗阻及肿瘤进展。", {"history": ["胰腺癌", "肠梗阻"]}))
    add(_sc("Q07", "直肠癌术后造口病史", "现病史：直肠癌术后造口状态，近3日腹胀，大便排出减少，无呕血黑便。查体：腹软，造口可见少量排气。", {"history": ["直肠癌术后", "查体"]}))
    add(_sc("Q08", "外院影像病理资料", "外院检查：2026-05-20胸腹部CT提示右肺占位伴胸腔积液；病理：腺癌。入院诊断：肺恶性肿瘤；胸腔积液。", {"history": ["胸腹部CT", "病理", "胸腔积液"]}))
    add(_sc("Q09", "中医四诊资料", "中医诊断：癌病；中医证型：脾虚气滞证。望闻问切：神疲乏力，纳差，眠一般，小便可，大便偏干，舌淡，苔薄白，脉细。", {"history": ["中医证型", "舌淡", "脉细"]}))
    add(_sc("Q10", "无固定格式病史", "患者男72岁，肺癌免疫治疗后，近1周乏力纳差，偶有胸闷气促，家属要求中西医结合调理，资料待补充。", {"history": ["肺癌免疫治疗后", "资料待补充"]}))

    # Labs-only snippets.
    add(_sc("Q11", "常见异常化验", "血红蛋白 92 g/L ↓\n白蛋白：31.2 g/L L\n钾 3.2 mmol/L 3.5-5.5\nCRP 56.8 mg/L ↑\nCEA 8.9 ng/mL H", {"labs": ["血红蛋白", "白蛋白", "CRP", "CEA"]}))
    add(_sc("Q12", "OCR单日生化血常规尿检", "2026-03-06生化仪（VITROS350）:＃血淀粉酶145.0UL↑，＃钙2.03mmolL1，＃尿素12.15mmoL↑，＃白蛋白24.2g/L1，＃天冬氨酸氨基转移酶44.0UL↑，＃脂肪酶417UL↑；2026-03-06血球仪（XN100）:＃C-反应蛋白17.91mg/L↑，＃降钙素原0.086ng/ml↑，＃血红蛋白量75g/L1；", {"labs": ["血淀粉酶145.0", "白蛋白24.2", "脂肪酶417", "血红蛋白量75"]}))
    add(_sc("Q13", "多日血红蛋白趋势", "2026-05-20 血红蛋白75g/L↓；2026-05-22 血红蛋白82g/L↓；2026-05-24 血红蛋白88g/L↓", {"labs": ["2026-05-20", "血红蛋白88"]}))
    add(_sc("Q14", "尿常规感染线索", "尿液流水线（UF100）:尿白细胞酯酶3+，尿亚硝酸盐+↑，尿蛋白1+，尿隐血1+，白细胞523.7/uL↑，尿微量白蛋白94.36mg/L↑；", {"labs": ["尿白细胞酯酶", "尿亚硝酸盐", "白细胞523.7"]}))
    add(_sc("Q15", "凝血纤溶异常", "2026-03-06凝血仪SYNTH100:凝血酶原时间12.5s↑，纤维蛋白原3.95g/L↑，纤维蛋白（原）降解产物11.4ug/mL↑，D-二聚体4.67mg/LFEU↑；", {"labs": ["凝血酶原时间", "D-二聚体4.67"]}))
    add(_sc("Q16", "肝功能胆红素", "ALT126U/L↑，AST158U/L↑，ALP286U/L↑，GGT332U/L↑，总胆红素96umol/L↑，直接胆红素68umol/L↑，白蛋白29g/L↓", {"labs": ["总胆红素96", "直接胆红素68", "白蛋白29"]}))
    add(_sc("Q17", "肾功能电解质", "尿素12.15mmol/L↑，肌酐55.7umol/L，eGFR87.41ml/min/1.73m2，钾4.7mmol/L，氯112.3mmol/L↑，钙2.03mmol/L↓", {"labs": ["尿素12.15", "氯112.3", "钙2.03"]}))
    add(_sc("Q18", "血气分析", "血气分析：pH7.32，PaO2 68mmHg↓，PaCO2 50mmHg↑，乳酸3.2mmol/L↑，碳酸氢根20mmol/L↓。", {"labs": ["血气分析", "PaO2", "乳酸3.2"]}))
    add(_sc("Q19", "肿瘤标志物", "CEA8.9ng/mL H，CA19-9 188U/mL↑，CA125 62U/mL↑，AFP3ng/mL。", {"labs": ["CEA8.9", "CA19-9", "CA125"]}))
    add(_sc("Q20", "甲状腺功能", "甲状腺功能：TSH0.02mIU/L↓，FT3 2.1pmol/L↓，FT4 28pmol/L↑，需结合免疫治疗史。", {"labs": ["TSH0.02", "FT4 28"]}))

    # Orders-only snippets.
    add(_sc("Q21", "抗感染护胃营养补钾", "医嘱：注射用头孢替安1gq12h静脉点滴；盐酸雷尼替丁50mgq12h静脉点滴；复方氨基酸250mlqd静脉点滴；氯化钾颗粒1g口服。", {"orders": ["头孢替安", "雷尼替丁", "复方氨基酸", "氯化钾"]}))
    add(_sc("Q22", "止痛止吐通便", "盐酸羟考酮缓释片10mgbid口服；托烷司琼5mgqd静推；乳果糖口服液15mlbid口服。", {"orders": ["羟考酮", "托烷司琼", "乳果糖"]}))
    add(_sc("Q23", "吸氧雾化祛痰", "吸氧prn；布地奈德雾化吸入bid；盐酸氨溴索30mgq12h静推；监测血氧饱和度。", {"orders": ["吸氧", "雾化", "氨溴索"]}))
    add(_sc("Q24", "化疗相关医嘱", "奥沙利铂150mgd1静脉点滴；卡培他滨片口服；昂丹司琼8mg静推；水化补液。", {"orders": ["奥沙利铂", "卡培他滨", "昂丹司琼"]}))
    add(_sc("Q25", "靶向免疫治疗医嘱", "贝伐珠单抗300mg静脉点滴；替雷利珠单抗200mg静脉点滴；治疗前后监测生命体征。", {"orders": ["贝伐珠单抗", "替雷利珠单抗"]}))
    add(_sc("Q26", "抗凝利尿", "低分子肝素钙皮下注射qd；呋塞米20mg静推；托拉塞米10mgqd静推；记录出入量。", {"orders": ["皮下注射", "呋塞米", "出入量"]}))
    add(_sc("Q27", "中医适宜技术", "针灸qd；艾灸qd；穴位贴敷qd；耳穴压豆；中药封包外用。", {"orders": ["针灸", "艾灸", "穴位贴敷", "中药封包"]}))
    add(_sc("Q28", "肠内营养", "肠内营养乳剂500mlqd经口；复方氨基酸注射液250mlqd静脉点滴；低盐低脂饮食。", {"orders": ["肠内营养", "氨基酸", "低盐"]}))
    add(_sc("Q29", "白蛋白血制品", "人血白蛋白10gmd静脉点滴；备红细胞2U；必要时输注悬浮红细胞。", {"orders": ["人血白蛋白", "备红细胞"]}))
    add(_sc("Q30", "护理饮食监测", "二级护理；半流质饮食；监测生命体征q4h；记24小时出入量；卧床休息。", {"orders": ["二级护理", "半流质", "生命体征"]}))

    # Herbal formulas.
    add(_sc("Q31", "益气健脾方", "黄芪30g 党参15g 白术12g 茯苓15g 陈皮6g 半夏9g 甘草6g", {"formula": ["黄芪30g", "党参15g"]}))
    add(_sc("Q32", "多行中药处方", "黄芪 30g\n当归 12g\n鸡血藤 30g\n白术 12g\n茯苓 15g\n炙甘草 6g", {"formula": ["鸡血藤", "炙甘草"]}))
    add(_sc("Q33", "中文克剂量", "太子参20克，麦冬15克，五味子6克，白术12克，茯苓15克，甘草6克。", {"formula": ["太子参20克", "麦冬15克"]}))
    add(_sc("Q34", "方药带煎服法", "方药：柴胡10g 白芍15g 当归12g 茯苓15g 白术12g 炙甘草6g；每日1剂，水煎服，早晚分服。", {"formula": ["柴胡10g", "水煎服"]}))
    add(_sc("Q35", "湿热蕴结方", "中药处方：茵陈20g 栀子10g 大黄6g 黄芩10g 茯苓15g 白术12g 甘草6g", {"formula": ["茵陈20g", "大黄6g"]}))
    add(_sc("Q36", "痰瘀互结方", "半夏9g 陈皮6g 茯苓15g 厚朴10g 丹参20g 莪术10g 甘草6g", {"formula": ["丹参20g", "莪术10g"]}))
    add(_sc("Q37", "阴虚内热方", "北沙参15g 麦冬15g 生地15g 玄参12g 女贞子15g 旱莲草15g 甘草6g", {"formula": ["北沙参15g", "女贞子15g"]}))
    add(_sc("Q38", "气滞血瘀方", "郁金12g 川芎10g 赤芍12g 桃仁10g 红花6g 延胡索12g 甘草6g", {"formula": ["郁金12g", "红花6g"]}))
    add(_sc("Q39", "无空格处方", "黄芪30g党参15g白术12g茯苓15g陈皮6g半夏9g甘草6g", {"formula": ["黄芪30g", "甘草6g"]}))
    add(_sc("Q40", "方剂加中医治疗文字", "中药汤剂：黄芪30g 党参15g 白术12g 茯苓15g 砂仁6g；配合穴位贴敷。", {"formula": ["黄芪30g", "砂仁6g"], "orders": ["穴位贴敷"]}))

    # Mixed realistic quick-paste blocks.
    add(_sc("Q41", "病史检验医嘱中药分段混贴", "主诉：胃癌术后乏力1月。\n2026-05-24生化：白蛋白24g/L↓，CRP38mg/L↑。\n医嘱：头孢替安1gq12h静脉点滴；人血白蛋白10g静脉点滴。\n中药处方：黄芪30g 党参15g 白术12g 茯苓15g 甘草6g", {"history": ["胃癌术后"], "labs": ["白蛋白24"], "orders": ["头孢替安"], "formula": ["黄芪30g"]}))
    add(_sc("Q42", "单行带标题混贴", "主诉：肺癌治疗后发热3天；化验：CRP86mg/L↑，PCT1.2ng/ml↑；医嘱：哌拉西林他唑巴坦4.5gq8h静脉点滴；方药：黄芪30g 白术12g 茯苓15g 甘草6g", {"history": ["肺癌治疗后"], "labs": ["CRP86"], "orders": ["哌拉西林"], "formula": ["白术12g"]}))
    add(_sc("Q43", "今日病情加复查和医嘱", "今日病情：患者咳嗽较前减轻，仍乏力纳差。\n复查化验：CRP45mg/L↑，白细胞8.6×10^9/L。\n治疗上：继续抗感染、氨溴索祛痰及营养支持。", {"daily": ["咳嗽较前减轻"], "labs": ["CRP45"], "orders": ["抗感染", "氨溴索"]}))
    add(_sc("Q44", "诊断证型方药混贴", "西医诊断：结肠恶性肿瘤化疗后；骨髓抑制。中医诊断：癌病；中医证型：气血两虚证。方药：黄芪30g 当归12g 鸡血藤30g 甘草6g。", {"history": ["结肠恶性肿瘤", "气血两虚证"], "formula": ["鸡血藤30g"]}))
    add(_sc("Q45", "病史中夹检验结果", "现病史：患者胃癌术后纳差，今日外院回报白蛋白24.2g/L↓、血红蛋白75g/L↓，拟补充营养支持后复查。", {"history": ["胃癌术后"], "labs": ["白蛋白24.2", "血红蛋白75"]}))
    add(_sc("Q46", "OCR医嘱大段混入换行", "（国）氯化钠注射液（100ml）100mlq12h静脉点滴；（市）注射用盐酸头孢他啶1.5gq12h静脉点滴；（国）盐酸雷尼替丁注射液50mgq12h静推；（国）氯化钾注射液0.75gqd静脉点滴。", {"orders": ["头孢他啶", "雷尼替丁", "氯化钾"]}))
    add(_sc("Q47", "处方含口服仍归中药", "中药处方：黄芪30g 党参15g 白术12g 茯苓15g 陈皮6g 半夏9g 甘草6g，每日一剂，水煎服，口服。", {"formula": ["黄芪30g", "口服"]}, {"orders": ["黄芪30g"]}))
    add(_sc("Q48", "中成药不是中药处方", "医嘱：归脾合剂15mltid口服；康艾注射液60mlqd静脉点滴；清开灵注射液20mlqd静脉点滴。", {"orders": ["归脾合剂", "康艾注射液", "清开灵"]}, {"formula": ["归脾合剂"]}))
    add(_sc("Q49", "影像加实验室", "辅助检查：胸部CT提示双肺感染，右侧胸腔积液。检验：CRP56mg/L↑，D-二聚体2.1mg/LFEU↑。", {"history": ["胸部CT", "胸腔积液"], "labs": ["CRP56", "D-二聚体2.1"]}))
    add(_sc("Q50", "全流程杂乱一行", "患者男69岁胃癌术后乏力纳差；今日患者腹胀较前缓解，生命体征平稳；2026-05-24生化仪:白蛋白28g/L↓，钾3.1mmol/L↓；医嘱：复方氨基酸250mlqd静脉点滴，氯化钾1g口服；黄芪30g 党参15g 白术12g 茯苓15g 甘草6g", {"history": ["胃癌术后"], "daily": ["腹胀较前缓解"], "labs": ["白蛋白28", "钾3.1"], "orders": ["复方氨基酸", "氯化钾"], "formula": ["黄芪30g"]}))

    return s


def run_quick_paste_batch(output_dir: str = "") -> Dict:
    started = time.time()
    output_dir = output_dir or os.path.join(tempfile.gettempdir(), "MedicalRecordAssistantQuickPaste50")
    os.makedirs(output_dir, exist_ok=True)
    results = []
    sections_md = [
        "# 快速粘贴 50 个临床场景验收报告",
        "",
        "目标：模拟医生从病史、化验、医嘱、中药处方和今日病情中直接复制的混合文本，验证快速粘贴能否正确分栏，并保留需人工审核的原文。",
        "",
    ]
    for scenario in build_quick_paste_scenarios():
        split = split_quick_input(scenario.text)
        field_text = _as_dict(split)
        expected = {
            field: {token: token in field_text[field] for token in tokens}
            for field, tokens in scenario.expected.items()
        }
        forbidden = {
            field: {token: token not in field_text[field] for token in tokens}
            for field, tokens in scenario.forbidden.items()
        }
        passed = all(all(tokens.values()) for tokens in expected.values()) and all(
            all(tokens.values()) for tokens in forbidden.values()
        )
        results.append({
            "scenario_id": scenario.scenario_id,
            "title": scenario.title,
            "passed": passed,
            "expected": expected,
            "forbidden": forbidden,
            "sections": field_text,
            "clinical_note": scenario.clinical_note,
        })
        sections_md.extend([
            "## {0} {1}".format(scenario.scenario_id, scenario.title),
            "",
            "- 结论：{0}".format("通过" if passed else "需复核"),
            "- 病史栏：{0}".format(_preview(field_text["history"])),
            "- 化验栏：{0}".format(_preview(field_text["labs"])),
            "- 医嘱栏：{0}".format(_preview(field_text["orders"])),
            "- 中药栏：{0}".format(_preview(field_text["formula"])),
            "- 今日病情栏：{0}".format(_preview(field_text["daily"])),
            "",
        ])

    report_md = "\n".join(sections_md).strip() + "\n"
    md_path = os.path.join(output_dir, "quick_paste_50_report.md")
    txt_path = os.path.join(output_dir, "quick_paste_50_report.txt")
    docx_path = os.path.join(output_dir, "quick_paste_50_report.docx")
    json_path = os.path.join(output_dir, "quick_paste_50_report.json")
    export_text_to_txt(md_path, report_md)
    export_text_to_txt(txt_path, report_md)
    export_text_to_docx(docx_path, report_md, title="快速粘贴 50 个临床场景验收报告")
    result = {
        "success": all(item["passed"] for item in results),
        "elapsed_seconds": round(time.time() - started, 3),
        "scenario_count": len(results),
        "output_dir": output_dir,
        "markdown_path": md_path,
        "txt_path": txt_path,
        "docx_path": docx_path,
        "json_path": json_path,
        "scenarios": results,
    }
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    return result


def _sc(
    scenario_id: str,
    title: str,
    text: str,
    expected: Dict[str, List[str]],
    forbidden: Dict[str, List[str]] = None,
    clinical_note: str = "",
) -> QuickPasteScenario:
    return QuickPasteScenario(
        scenario_id=scenario_id,
        title=title,
        text=text,
        expected=expected,
        forbidden=forbidden or {},
        clinical_note=clinical_note,
    )


def _as_dict(split: QuickSections) -> Dict[str, str]:
    return {field: getattr(split, field) for field in FIELDS}


def _preview(text: str, limit: int = 220) -> str:
    text = " ".join((text or "空").split())
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "..."
