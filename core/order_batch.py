"""Order paste acceptance batch for oncology ward style HIS exports."""
from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from typing import Dict, List

from core.export_word import export_text_to_docx, export_text_to_txt
from core.order_engine import OrderEngine


@dataclass
class OrderScenario:
    scenario_id: str
    title: str
    text: str
    expected: List[str]
    forbidden: List[str] = field(default_factory=list)
    min_parsed: int = 0
    note: str = ""


def build_order_scenarios() -> List[OrderScenario]:
    s: List[OrderScenario] = []
    add = s.append
    add(_sc("O01", "单纯抗感染", "注射用头孢替安1gq12h静脉点滴", ["抗感染"], min_parsed=1))
    add(_sc("O02", "单纯氯化钠溶媒不过度解读", "氯化钠注射液100mlqd静脉点滴", ["补液及维持静脉通路"], ["纠正电解质紊乱", "营养支持"], min_parsed=1))
    add(_sc("O03", "单纯葡萄糖溶媒不过度解读", "5%葡萄糖注射液250mlqd静脉点滴", ["补液及维持静脉通路"], ["营养支持", "纠正电解质紊乱"], min_parsed=1))
    add(_sc("O04", "补钾口服", "氯化钾颗粒1g口服", ["纠正电解质紊乱", "氯化钾"], ["抗感染"], min_parsed=1))
    add(_sc("O05", "补钙静推", "葡萄糖酸钙注射液1gqd静推", ["纠正电解质紊乱", "葡萄糖酸钙"], min_parsed=1))
    add(_sc("O06", "碳酸氢钠纠酸", "碳酸氢钠注射液125ml静脉点滴", ["纠正电解质紊乱"], min_parsed=1))
    add(_sc("O07", "溶媒加头孢", "氯化钠注射液100mlq12h静脉点滴；注射用头孢他啶1.5gq12h静脉点滴", ["抗感染", "补液及维持静脉通路"], min_parsed=2))
    add(_sc("O08", "莫西沙星氯化钠不误当补钠", "盐酸莫西沙星氯化钠注射液250mlqd静脉点滴", ["抗感染", "莫西沙星"], ["纠正电解质紊乱"], min_parsed=1))
    add(_sc("O09", "亚胺培南西司他丁", "注射用亚胺培南西司他丁钠/氯化钠注射液100mlq8h静脉点滴", ["抗感染", "亚胺培南"], ["纠正电解质紊乱"], min_parsed=1))
    add(_sc("O10", "护胃抑酸", "盐酸雷尼替丁注射液50mgq12h静推；泮托拉唑40mgqd静脉点滴", ["护胃抑酸"], min_parsed=2))
    add(_sc("O11", "止痛", "盐酸羟考酮缓释片10mgbid口服；吲哚美辛栓50mg纳肛", ["止痛"], min_parsed=2))
    add(_sc("O12", "止吐", "托烷司琼5mgqd静推；昂丹司琼8mg静推", ["止吐"], min_parsed=2))
    add(_sc("O13", "营养支持组合", "复方氨基酸注射液250mlqd静脉点滴；中/长链脂肪乳注射液250mlqd静脉点滴；注射用多种维生素5mlqd静脉点滴", ["营养支持", "复方氨基酸", "脂肪乳"], min_parsed=3))
    add(_sc("O14", "人血白蛋白", "人血白蛋白10gmd静脉点滴", ["营养支持", "人血白蛋白"], min_parsed=1))
    add(_sc("O15", "甲地孕酮改善食欲", "醋酸甲地孕酮口服混悬液5mlqd口服", ["营养支持", "甲地孕酮"], min_parsed=1))
    add(_sc("O16", "化痰祛痰", "盐酸氨溴索注射液30mgq12h静推；羧甲司坦片0.5gtid口服", ["化痰祛痰"], min_parsed=2))
    add(_sc("O17", "吸氧雾化", "吸氧prn；布地奈德雾化吸入bid", ["平喘改善呼吸道症状", "吸氧"], min_parsed=1))
    add(_sc("O18", "平喘呼吸兴奋", "二羟丙茶碱注射液0.25g静推；尼可刹米注射液0.375g静推；盐酸洛贝林注射液3mg静推", ["平喘改善呼吸道症状"], min_parsed=3))
    add(_sc("O19", "脱水利尿", "甘露醇注射液125mlq12h静脉点滴；托拉塞米注射液10mgqd静推；呋塞米20mg静推", ["脱水利尿"], min_parsed=3))
    add(_sc("O20", "循环支持", "盐酸多巴胺注射液100mg静脉点滴；重酒石酸间羟胺注射液10mg静脉点滴", ["循环支持"], min_parsed=2))
    add(_sc("O21", "抗凝", "低分子肝素钙5000IU皮下注射qd；利伐沙班片10mgqd口服", ["抗凝"], ["纠正电解质紊乱"], min_parsed=2))
    add(_sc("O22", "止血凝血支持", "维生素K1注射液10mgqd肌肉注射；氨甲环酸注射液1g静脉点滴", ["止血及凝血功能支持"], min_parsed=2))
    add(_sc("O23", "糖皮质激素", "地塞米松磷酸钠注射液2.5mgqd静推；甲泼尼龙40mg静脉点滴", ["糖皮质激素抗炎减轻水肿"], min_parsed=2))
    add(_sc("O24", "保肝退黄", "还原型谷胱甘肽1.2gqd静脉点滴；腺苷蛋氨酸1gqd静脉点滴；熊去氧胆酸胶囊250mgtid口服", ["保肝退黄"], min_parsed=3))
    add(_sc("O25", "通便胃肠调节", "乳果糖口服液15mlbid口服；莫沙必利片5mgtid口服", ["通便及胃肠功能调节"], min_parsed=2))
    add(_sc("O26", "输血血制品支持", "备红细胞2U；必要时输注悬浮红细胞；输注血小板1治疗量", ["输血及血制品支持"], min_parsed=1))
    add(_sc("O27", "口腔护理含漱", "西帕依固龈液5mltid含漱；口腔护理bid", ["口腔护理"], min_parsed=1))
    add(_sc("O28", "降糖", "门冬胰岛素6U餐前皮下注射；二甲双胍0.5gbid口服", ["血糖管理"], min_parsed=2))
    add(_sc("O29", "心血管基础用药", "缬沙坦氨氯地平片80mg:5mgqdpo（自备）；富马酸比索洛尔片2.5mgqd口服；普伐他汀钠片20mgqn口服", ["基础心血管用药"], min_parsed=3))
    add(_sc("O30", "神经精神基础用药", "草酸艾司西酞普兰10mgqdpo（自备）；丙戊酸钠片0.2gtid口服；地西泮注射液10mg静推", ["神经精神类基础用药"], min_parsed=3))
    add(_sc("O31", "化疗医嘱", "奥沙利铂150mgd1静脉点滴；卡培他滨片1.5gbid口服；昂丹司琼8mg静推", ["抗肿瘤及肿瘤辅助治疗", "止吐"], min_parsed=3))
    add(_sc("O32", "靶向免疫治疗", "贝伐珠单抗300mg静脉点滴；替雷利珠单抗200mg静脉点滴", ["抗肿瘤及肿瘤辅助治疗"], min_parsed=2))
    add(_sc("O33", "中成药抗肿瘤辅助", "康艾注射液60mlqd静脉点滴；通关藤注射液（消癌平注射液）20mlqd静脉点滴；清开灵注射液20mlqd静脉点滴", ["中医辨证及中成药治疗"], min_parsed=3))
    add(_sc("O34", "中药汤剂", "中药汤剂 每日一剂 水煎服", ["中医辨证及中成药治疗"], ["抗感染"], min_parsed=0))
    add(_sc("O35", "中医适宜技术", "针灸qd；艾灸qd；穴位贴敷qd；耳穴压豆；中药封包外用", ["中医适宜技术"], min_parsed=1))
    add(_sc("O36", "护理饮食监测", "二级护理；半流质饮食；监测生命体征q4h；记24小时出入量；卧床休息", ["护理、饮食及监测"], min_parsed=0))
    add(_sc("O37", "无分号逐行医嘱", "注射用头孢替安1gq12h静脉点滴\n盐酸雷尼替丁50mgq12h静推\n复方氨基酸250mlqd静脉点滴\n氯化钾1g口服", ["抗感染", "护胃抑酸", "营养支持", "纠正电解质紊乱"], min_parsed=4))
    add(_sc("O38", "换行续行医嘱", "人血白蛋白\n（10gmd静脉点滴）\n注射用头孢他啶\n（1.5gq12h静脉点滴）", ["营养支持", "抗感染"], min_parsed=2))
    add(_sc("O39", "OCR带采购前缀", "（国）（齐都）氯化钠注射液（100ml）100mlq12h静脉点滴；（市）注射用盐酸头孢他啶（带）1.5gq12h静脉点滴；（国）盐酸雷尼替丁注射液1支（50mgmd静推）", ["补液及维持静脉通路", "抗感染", "护胃抑酸"], min_parsed=3))
    add(_sc("O40", "大段肿瘤科支持医嘱", "缬沙坦氨氯地平片80mg:5mgqdpo（自备）；草酸艾司西酞普兰10mgqdpo（自备）；康艾注射液60mlqd静脉点滴；复方氨基酸250mlqd静脉点滴；人血白蛋白10gmd静脉点滴；盐酸氨溴索30mgq12h静推；注射用头孢替安1gq12h静脉点滴；氯化钾颗粒15gnd口服；甘露醇125mlq12h静脉点滴；盐酸多巴胺100mg静脉点滴；重酒石酸间羟胺10mg静脉点滴；维生素K1注射液10mgqd肌肉注射；地塞米松2.5mgqd静推", ["抗感染", "营养支持", "纠正电解质紊乱", "脱水利尿", "循环支持", "止血及凝血功能支持", "糖皮质激素抗炎减轻水肿", "中医辨证及中成药治疗"], ["抗凝"], min_parsed=12))
    add(_sc("O41", "仅自备基础药", "缬沙坦氨氯地平片80mg:5mgqdpo（自备）；草酸艾司西酞普兰10mgqdpo（自备）", ["基础心血管用药", "神经精神类基础用药"], ["抗感染", "营养支持"], min_parsed=2))
    add(_sc("O42", "单纯冲管不当成治疗", "氯化钠注射液20mlqd静推；氯化钠注射液10mlmd静推", [], ["纠正电解质紊乱", "营养支持"], min_parsed=2))
    add(_sc("O43", "白蛋白加利尿", "人血白蛋白10g静脉点滴；呋塞米20mg静推", ["营养支持", "脱水利尿"], min_parsed=2))
    add(_sc("O44", "抗真菌", "伏立康唑200mgq12h静脉点滴；卡泊芬净50mgqd静脉点滴", ["抗真菌"], min_parsed=2))
    add(_sc("O45", "口服抗凝不是补钙", "利伐沙班片10mgqd口服；低分子肝素钙皮下注射qd", ["抗凝"], ["纠正电解质紊乱"], min_parsed=2))
    add(_sc("O46", "复方电解质补液和电解质", "复方电解质醋酸钠葡萄糖注射液250mlqd静脉点滴", ["补液及维持静脉通路", "纠正电解质紊乱"], ["营养支持"], min_parsed=1))
    add(_sc("O47", "中药颗粒医嘱不是草药处方", "中药颗粒10g早晚冲服；归脾合剂15mltid口服", ["中医辨证及中成药治疗"], min_parsed=2))
    add(_sc("O48", "无剂量文字医嘱", "继续抗感染治疗；予护胃、营养支持；密切监测生命体征", ["抗感染", "护胃抑酸", "营养支持", "护理、饮食及监测"], min_parsed=0))
    add(_sc("O49", "空医嘱", "", [], ["抗感染", "营养支持"], min_parsed=0))
    add(_sc("O50", "未知药保留人工确认", "某某试验药1支静脉点滴；头孢替安1gq12h静脉点滴", ["抗感染", "部分医嘱需人工确认"], min_parsed=2))
    return s


def run_order_batch(output_dir: str = "") -> Dict:
    started = time.time()
    output_dir = output_dir or os.path.join(tempfile.gettempdir(), "MedicalRecordAssistantOrder50")
    os.makedirs(output_dir, exist_ok=True)
    engine = OrderEngine()
    rows = []
    report = [
        "# 医嘱粘贴 50 场景验收报告",
        "",
        "本报告专门验证医嘱粘贴后的拆条、分类和病程语言生成，重点排查溶媒误判、无分号换行、大段 OCR/HIS 导出和凭空添加治疗。",
        "",
    ]
    for sc in build_order_scenarios():
        analysis = engine.analyze(sc.text)
        combined = analysis.treatment_summary + "\n" + "\n".join(c.label for c in analysis.categories)
        expected = {token: token in combined for token in sc.expected}
        forbidden = {token: token not in combined for token in sc.forbidden}
        parsed_ok = analysis.parsed_count >= sc.min_parsed
        passed = all(expected.values()) and all(forbidden.values()) and parsed_ok
        rows.append({
            "scenario_id": sc.scenario_id,
            "title": sc.title,
            "passed": passed,
            "expected": expected,
            "forbidden": forbidden,
            "parsed_count": analysis.parsed_count,
            "min_parsed": sc.min_parsed,
            "summary": analysis.treatment_summary,
            "categories": [
                {
                    "key": c.key,
                    "label": c.label,
                    "orders": c.matched_orders,
                    "keywords": c.matched_keywords,
                }
                for c in analysis.categories
            ],
            "unparsed_lines": analysis.unparsed_lines,
        })
        report.extend([
            "## {0} {1}".format(sc.scenario_id, sc.title),
            "",
            "- 结论：{0}".format("通过" if passed else "需复核"),
            "- 解析条数：{0}，要求不少于：{1}".format(analysis.parsed_count, sc.min_parsed),
            "- 摘要：{0}".format(analysis.treatment_summary),
            "- 类别：{0}".format("、".join(c.label for c in analysis.categories) or "未识别明确类别"),
            "- 需人工确认：{0}".format("；".join(analysis.unparsed_lines) if analysis.unparsed_lines else "无"),
            "",
        ])
    report_text = "\n".join(report).strip() + "\n"
    md_path = os.path.join(output_dir, "order_50_report.md")
    txt_path = os.path.join(output_dir, "order_50_report.txt")
    docx_path = os.path.join(output_dir, "order_50_report.docx")
    json_path = os.path.join(output_dir, "order_50_report.json")
    export_text_to_txt(md_path, report_text)
    export_text_to_txt(txt_path, report_text)
    export_text_to_docx(docx_path, report_text, title="医嘱粘贴 50 场景验收报告")
    result = {
        "success": all(row["passed"] for row in rows),
        "elapsed_seconds": round(time.time() - started, 3),
        "scenario_count": len(rows),
        "output_dir": output_dir,
        "markdown_path": md_path,
        "txt_path": txt_path,
        "docx_path": docx_path,
        "json_path": json_path,
        "scenarios": rows,
    }
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    return result


def _sc(
    scenario_id: str,
    title: str,
    text: str,
    expected: List[str],
    forbidden: List[str] = None,
    min_parsed: int = 0,
    note: str = "",
) -> OrderScenario:
    return OrderScenario(
        scenario_id=scenario_id,
        title=title,
        text=text,
        expected=expected,
        forbidden=forbidden or [],
        min_parsed=min_parsed,
        note=note,
    )
