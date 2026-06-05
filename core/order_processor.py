"""
医嘱处理模块 - Order Processor
支持多种格式识别，提供双输出模式（首程逐条 / 首主治一段式）
兼容Python 3.8 / Win7
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

try:
    from ..utils.db_loader import get_medication_df
except (ImportError, ValueError):
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from utils.db_loader import get_medication_df


# ─────────────────────────────────────────
# 1. 频次映射（中英文混合支持）
# ─────────────────────────────────────────
FREQ_MAP = {
    # 英文标准
    "qd": "qd", "bid": "bid", "tid": "tid", "qid": "qid",
    "q6h": "q6h", "q8h": "q8h", "q12h": "q12h", "q4h": "q4h",
    "qod": "qod", "qw": "qw", "biw": "biw", "q3w": "q3w",
    "qn": "qn", "prn": "prn", "ac": "ac", "pc": "pc",
    "md": "md", "st": "st", "nd": "nd",
    # 中文频次
    "每日一次": "qd", "每日1次": "qd", "一日一次": "qd", "日一次": "qd",
    "每日两次": "bid", "每日2次": "bid", "一日两次": "bid", "日两次": "bid",
    "每日三次": "tid", "每日3次": "tid", "一日三次": "tid", "日三次": "tid",
    "每日四次": "qid", "每日4次": "qid", "一日四次": "qid",
    "每8小时": "q8h", "每8小时一次": "q8h",
    "每12小时": "q12h", "每12小时一次": "q12h",
    "每6小时": "q6h", "每6小时一次": "q6h",
    "每隔一天": "qod", "隔日": "qod",
    "睡前": "qn", "必要时": "prn", "餐前": "ac", "餐后": "pc",
    "即刻": "st", "立即": "st",
}

# 频次显示名（用于输出）
FREQ_DISPLAY = {
    "qd": "qd", "bid": "bid", "tid": "tid", "qid": "qid",
    "q6h": "q6h", "q8h": "q8h", "q12h": "q12h", "q4h": "q4h",
    "qod": "qod", "qw": "qw", "qn": "qn", "prn": "prn",
    "ac": "ac", "pc": "pc", "md": "md", "st": "st",
    "biw": "biw", "q3w": "q3w",
}

# ─────────────────────────────────────────
# 2. 给药途径映射
# ─────────────────────────────────────────
ROUTE_MAP = {
    # 英文缩写
    "po": "po", "iv": "iv", "im": "im", "ivgtt": "静脉滴注",
    "ih": "ih", "sc": "ih",
    # 中文
    "口服": "po", "静脉点滴": "静脉滴注", "静滴": "静脉滴注",
    "静脉注射": "静推", "静脉推注": "静推",
    "静推": "静推",
    "肌注": "im", "肌肉注射": "im",
    "皮下注射": "ih", "皮下": "ih",
    "舌下含服": "舌下", "舌下": "舌下",
    "雾化吸入": "雾化吸入", "雾化": "雾化吸入",
    "外用": "外用", "局部外用": "外用",
    "直肠给药": "直肠给药", "灌肠": "灌肠",
    "纳肛": "纳肛", "塞肛": "纳肛",
    "含漱": "含漱", "含激": "含漱", "合漱": "含漱",
    "鼻饲": "鼻饲",
}

# 中文途径关键词（按长度降序，优先匹配长的）
ROUTE_CN_KEYS = sorted(
    [k for k in ROUTE_MAP if any("\u4e00" <= c <= "\u9fff" for c in k)],
    key=len, reverse=True
)
# 英文途径关键词
ROUTE_EN_KEYS = [k for k in ROUTE_MAP if all(c.isascii() for c in k)]

# ─────────────────────────────────────────
# 3. 剂量正则
# ─────────────────────────────────────────
# 支持：mg, g, μg, ug, ml, mL, U, IU, 万U, 毫克, 克, 微克, 毫升
DOSE_RE = re.compile(
    r"(?P<num>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>万[IU]U|万U|万u|μg|ug|µg|mg|mL|ml|ML|IU|[gG]|[uU])\b",
    re.IGNORECASE
)
# 中文单位
DOSE_CN_RE = re.compile(
    r"(?P<num>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>毫克|微克|克|毫升|单位|万单位)"
)

# 复合制剂剂量：如 80mg:5mg / 160mg/12.5mg
_UNIT_PAT = r"(?:万[IU]U|万U|万u|μg|ug|µg|mg|mL|ml|ML|IU|[gG])"
COMPOUND_DOSE_RE = re.compile(
    r"(?P<num1>\d+(?:\.\d+)?)\s*(?P<unit1>{u})"
    r"\s*[:\/]\s*"
    r"(?P<num2>\d+(?:\.\d+)?)\s*(?P<unit2>{u})".format(u=_UNIT_PAT),
    re.IGNORECASE,
)

# 无词界剂量匹配（用于"10mgqdpo"/"15gnd"等无空格写法）
DOSE_RE_NOBB = re.compile(
    r"(\d+(?:\.\d+)?)\s*(万[IU]U|万U|万u|μg|ug|µg|mg|mL|ml|ML|IU|[gG]|[uU])",
    re.IGNORECASE,
)

# 频次+途径连写识别（如 qdpo, bidiv, q12hpo）
_FREQ_JOIN_PAT = (
    r"(?:q[1-9][0-9]*h|q[1-9][0-9]*d"
    r"|qd|bid|tid|qid|qn|qod|qw|prn|ac|pc|md|st|nd|biw)"
)
_ROUTE_JOIN_PAT = r"(?:ivgtt|po|iv|im|ih|sc)"
FREQ_ROUTE_JOINED_RE = re.compile(
    r"(?<![A-Za-z\d])(?P<freq>{f})(?P<route>{r})(?![A-Za-z\d])".format(
        f=_FREQ_JOIN_PAT, r=_ROUTE_JOIN_PAT),
    re.IGNORECASE,
)

CN_UNIT_MAP = {
    "毫克": "mg", "微克": "μg", "克": "g",
    "毫升": "ml", "单位": "U", "万单位": "万U",
}

# IV组合正则：NS 100ml + 头孢曲松 2g
IV_COMBO_RE = re.compile(
    r"(?P<solvent>[A-Z0-9%]+\s+\d+(?:\.\d+)?\s*ml)\s*[\+＋]\s*(?P<drugs>.+)",
    re.IGNORECASE
)

# ─────────────────────────────────────────
# 4. 内置药物用途表（常见药物快速查找）
# ─────────────────────────────────────────
BUILTIN_USE = {
    # 心血管
    "普伐他汀": "他汀类，降低LDL-C，调脂治疗",
    "阿司匹林": "抗血小板聚集，预防血栓事件",
    "氯吡格雷": "抗血小板聚集，预防血栓事件",
    "替格瑞洛": "抗血小板聚集，预防动脉血栓",
    "阿托伐他汀": "降低LDL-C，稳定动脉粥样硬化斑块",
    "瑞舒伐他汀": "降低LDL-C，调节血脂",
    "美托洛尔": "选择性β1受体阻滞剂，控制心率血压",
    "比索洛尔": "选择性β1受体阻滞剂，控制心率",
    "卡维地洛": "α+β受体阻滞剂，改善心功能",
    "缬沙坦": "血管紧张素II受体拮抗剂，降压保护心肾",
    "厄贝沙坦": "血管紧张素II受体拮抗剂，降压",
    "氯沙坦": "血管紧张素II受体拮抗剂，降压保肾",
    "依那普利": "ACEI，降压保护心肾",
    "培哚普利": "ACEI，降压改善心功能",
    "氨氯地平": "钙通道阻滞剂，降血压",
    "硝苯地平": "钙通道阻滞剂，降血压",
    "地高辛": "洋地黄类，正性肌力，控制房颤心室率",
    "胺碘酮": "抗心律失常，转复/维持窦律",
    "华法林": "抗凝治疗，预防血栓栓塞",
    "利伐沙班": "新型口服抗凝药，预防血栓",
    "达比加群": "直接凝血酶抑制剂，预防血栓",
    "呋塞米": "髓袢利尿剂，利尿消肿",
    "托拉塞米": "髓袢利尿剂，利尿消肿",
    "多巴胺": "升压，正性肌力，改善血流动力学",
    "间羟胺": "α受体激动剂，升压，补充血容量",
    "螺内酯": "保钾利尿/抗醛固酮，改善心衰预后",
    "托伐普坦": "精氨酸加压素受体拮抗剂，纠正低钠利水",
    "硝酸甘油": "扩冠减轻心脏前负荷，缓解心绞痛",
    "单硝酸异山梨酯": "扩冠，缓解心绞痛",
    # 内分泌
    "胰岛素": "降低血糖，调节糖代谢",
    "门冬胰岛素": "速效胰岛素，控制餐后血糖",
    "甘精胰岛素": "长效胰岛素，控制基础血糖",
    "二甲双胍": "双胍类降糖药，改善胰岛素抵抗",
    "恩格列净": "SGLT-2抑制剂，降糖保护心肾",
    "达格列净": "SGLT-2抑制剂，降糖保护心肾",
    "沙格列汀": "DPP-4抑制剂，降低餐后血糖",
    "西格列汀": "DPP-4抑制剂，降低餐后血糖",
    "阿卡波糖": "α-葡萄糖苷酶抑制剂，控制餐后血糖",
    "格列美脲": "磺脲类促泌剂，降低空腹和餐后血糖",
    "左甲状腺素": "甲状腺素替代治疗",
    "甲巯咪唑": "抗甲状腺药，抑制甲状腺素合成",
    # 消化
    "奥美拉唑": "质子泵抑制剂，抑酸护胃",
    "泮托拉唑": "质子泵抑制剂，抑酸护胃",
    "艾司奥美拉唑": "质子泵抑制剂，抑酸护胃",
    "雷贝拉唑": "质子泵抑制剂，抑酸护胃",
    "兰索拉唑": "质子泵抑制剂，抑酸护胃",
    "铝碳酸镁": "抗酸，保护胃黏膜",
    "多潘立酮": "多巴胺D2受体拮抗剂，促进胃动力止吐",
    "甲氧氯普胺": "促进胃动力，止吐",
    "蒙脱石散": "肠道黏膜保护，止泻",
    "复方谷氨酰胺": "保护肠黏膜，促进修复",
    # 保肝
    "复方甘草酸苷": "保肝抗炎，降低转氨酶",
    "谷胱甘肽": "抗氧化保肝",
    "还原型谷胱甘肽": "抗氧化保肝",
    "异甘草酸镁": "保肝降酶，抗炎",
    "双环醇": "保肝降酶",
    "熊去氧胆酸": "溶解胆固醇结石，改善胆汁淤积",
    "腺苷蛋氨酸": "保肝，改善胆汁淤积",
    # 抗感染
    "头孢曲松": "第三代头孢，抗感染",
    "头孢替安": "第二代头孢，广谱抗感染",
    "头孢唑林": "第一代头孢，抗感染",
    "头孢呋辛": "第二代头孢，抗感染",
    "头孢他啶": "第三代头孢，抗革兰阴性菌感染",
    "头孢哌酮": "第三代头孢，抗感染",
    "头孢哌酮舒巴坦": "β内酰胺/酶抑制剂，广谱抗感染",
    "美罗培南": "碳青霉烯类，广谱抗感染",
    "亚胺培南西司他丁": "碳青霉烯类，广谱抗感染",
    "哌拉西林他唑巴坦": "广谱抗感染，覆盖铜绿假单胞菌",
    "左氧氟沙星": "氟喹诺酮类，呼吸道及泌尿道感染",
    "莫西沙星": "氟喹诺酮类，社区获得性肺炎",
    "盐酸莫西沙星氯化钠注射液": "氟喹诺酮类，社区获得性肺炎",
    "莫西沙星氯化钠注射液": "氟喹诺酮类，社区获得性肺炎",
    "阿奇霉素": "大环内酯类，不典型病原体感染",
    "万古霉素": "糖肽类，MRSA等耐药阳性菌感染",
    "利奈唑胺": "噁唑烷酮类，MRSA/VRE感染",
    "卡泊芬净": "抗真菌，侵袭性念珠菌/曲霉菌感染",
    "伏立康唑": "广谱抗真菌，侵袭性曲霉菌感染",
    "甲硝唑": "硝基咪唑类，厌氧菌/原虫感染",
    # 呼吸
    "布地奈德": "吸入糖皮质激素，控制气道炎症",
    "沙丁胺醇": "短效β2受体激动剂，快速解除支气管痉挛",
    "沙美特罗": "长效β2受体激动剂，维持气道扩张",
    "噻托溴铵": "长效抗胆碱药，扩张支气管（COPD）",
    "氨溴索": "祛痰，稀化痰液",
    "乙酰半胱氨酸": "祛痰，溶解黏液",
    "羧甲司坦": "黏痰溶解剂，稀化痰液促进排出",
    "洛贝林": "呼吸兴奋剂，兴奋呼吸中枢",
    "尼可刹米": "呼吸兴奋剂，兴奋呼吸中枢",
    # 补液/电解质
    "氯化钠注射液": "补液/补钠",
    "葡萄糖注射液": "补充能量/稀释溶媒",
    "葡萄糖氯化钠注射液": "补液/能量支持",
    "复方电解质醋酸钠葡萄糖注射液": "补充电解质，补液",
    "甘油果糖氯化钠注射液": "降低颅内压，渗透性脱水",
    "甘油果糖氯化钠": "降低颅内压，渗透性脱水",
    "复方氨基酸注射液": "静脉营养，补充氨基酸",
    "氯化钾": "补钾，纠正低钾血症",
    "氯化钾注射液": "补钾",
    "氯化钾缓释片": "口服补钾",
    "葡萄糖酸钙注射液": "补钙，拮抗高钾心脏毒性",
    "硫酸镁注射液": "补镁，解痉",
    "碳酸氢钠注射液": "纠正代谢性酸中毒",
    # 中成药/肿瘤支持
    "康艾注射液": "扶正固本，增强免疫，肿瘤辅助治疗",
    "参麦注射液": "益气养阴，扶正固本",
    "华蟾素注射液": "清热解毒，抗肿瘤",
    "清开灵注射液": "清热解毒，化痰通络",
    "清开灵": "清热解毒，化痰通络",
    "通关藤注射液": "清热解毒，抗肿瘤",
    "通关藤": "清热解毒，抗肿瘤",
    "消癌平注射液": "清热解毒，抗肿瘤",
    "消癌平": "清热解毒，抗肿瘤",
    "大蒜素注射液": "天然抗菌，辅助抗感染",
    "大蒜素": "天然抗菌，辅助抗感染",
    "归脾合剂": "益气健脾，养血安神",
    "西帕依固龈液": "口腔含漱，消炎固龈",
    "醋酸甲地孕酮": "改善食欲，增加体重，肿瘤辅助治疗",
    "甲地孕酮": "改善食欲，增加体重，肿瘤辅助治疗",
    # H2受体阻滞剂/质子泵
    "雷尼替丁": "H2受体拮抗剂，抑酸护胃",
    "盐酸雷尼替丁": "H2受体拮抗剂，抑酸护胃",
    "西咪替丁": "H2受体拮抗剂，抑酸护胃",
    "法莫替丁": "H2受体拮抗剂，抑酸护胃",
    # 精神科
    "草酸艾司西酞普兰": "选择性5-HT再摄取抑制剂，抗抑郁",
    "艾司西酞普兰": "选择性5-HT再摄取抑制剂，抗抑郁",
    "氟西汀": "选择性5-HT再摄取抑制剂，抗抑郁",
    "帕罗西汀": "选择性5-HT再摄取抑制剂，抗抑郁",
    "舍曲林": "选择性5-HT再摄取抑制剂，抗抑郁",
    "地西泮": "苯二氮䓬类，抗焦虑、抗惊厥、肌松，用于焦虑症及癫痫持续状态。监测呼吸抑制",
    "丙戊酸钠": "抗癫痫药，稳定情绪",
    "劳拉西泮": "苯二氮䓬类，抗焦虑镇静",
    "阿普唑仑": "苯二氮䓬类，抗焦虑",
    "氯硝西泮": "苯二氮䓬类，抗癫痫/抗焦虑",
    # 止血/镇痛/其他
    "氨甲环酸": "止血，抑制纤溶",
    "甘露醇": "降低颅内压/渗透性利尿",
    "吲哚美辛": "非甾体抗炎药，解热镇痛抗炎",
    "哚美辛": "非甾体抗炎药，解热镇痛抗炎",
    "地塞米松": "糖皮质激素，抗炎抗过敏",
    "甲泼尼龙": "糖皮质激素，抗炎免疫抑制",
    "托烷司琼": "5-HT3受体拮抗剂，止吐",
    "昂丹司琼": "5-HT3受体拮抗剂，止吐",
    "帕洛诺司琼": "5-HT3受体拮抗剂，预防化疗后呕吐",
    "非格司亭": "粒细胞集落刺激因子，升白细胞",
    "人血白蛋白": "纠正低蛋白血症，维持胶体渗透压",
    "肝素": "抗凝，预防/治疗血栓",
    "低分子肝素": "抗凝，预防深静脉血栓",
    "依诺肝素": "低分子肝素，抗凝",
    # 静脉营养
    "注射用多种维生素": "补充多种维生素，静脉营养支持",
    "多种微量元素": "补充微量元素，静脉营养支持",
    "脂肪乳": "静脉营养，补充热量和必需脂肪酸",
    "中/长链脂肪乳": "静脉营养，补充热量和必需脂肪酸",
    "丙氨酰谷氨酰胺": "补充谷氨酰胺，保护肠黏膜",
    # 中成药注射剂/口服（TCM patent）
    "西黄丸": "清热解毒，消痈散结",
    "血必净注射液": "活血化瘀，清热解毒，抗脓毒症",
    "痰热清注射液": "清热化痰，解毒",
    "喜炎平注射液": "清热解毒，抗炎",
    "丹参注射液": "活血化瘀，改善微循环",
    "复方丹参注射液": "活血化瘀，改善心脑供血",
    "生脉注射液": "益气养阴，复脉固脱",
    "黄芪注射液": "益气固本，增强免疫",
    "艾迪注射液": "清热解毒，消瘀散结，益气扶正，抗肿瘤",
    "鸦胆子油乳注射液": "清热解毒，抗肿瘤",
    "榄香烯注射液": "抗肿瘤，增效减毒",
    "消癌平注射液": "清热解毒，抗肿瘤",
    "参附注射液": "回阳救逆，益气固脱",
    "注射用益气复脉": "益气复脉，养阴生津",
    "二羟丙茶碱": "甲基黄嘌呤类，扩张支气管，平喘",
}


# ─────────────────────────────────────────
# 5. 出院小结摘要配置
# ─────────────────────────────────────────
# 每项：(临床用途关键词, 简洁短语, 优先级)
# 优先级越小越先输出；相同优先级+相同短语的药物会合并为 "药A、药B利尿消肿"
SUMMARY_PHRASE_MAP = [
    # 0 中医药/中成药（最优先）
    ("扶正固本",     "益气扶正抗肿瘤",     0),
    ("益气扶正",     "益气扶正",           0),
    ("益气养阴",     "益气养阴固脱",       0),
    ("回阳救逆",     "回阳救逆固脱",       0),
    ("清热解毒",     "清热解毒",           0),
    ("活血化瘀",     "活血化瘀",           0),
    ("消瘀散结",     "消瘀散结",           0),
    ("清热化痰",     "清热化痰",           0),
    ("益气固本",     "益气固本",           0),
    # 1 抗肿瘤
    ("抗肿瘤",       "抗肿瘤治疗",         1),
    # 2 抗感染
    ("抗感染",       "抗感染",             2),
    ("抗菌",         "抗感染",             2),
    ("头孢",         "抗感染",             2),
    ("喹诺酮",       "抗感染",             2),
    ("青霉素",       "抗感染",             2),
    ("碳青霉烯",     "抗感染",             2),
    ("感染",         "抗感染",             2),
    ("抗病毒",       "抗病毒",             2),
    ("抗真菌",       "抗真菌治疗",         2),
    # 3 心血管
    ("抗血小板",     "抗血小板聚集",       3),
    ("抗凝",         "抗凝治疗",           3),
    ("降压",         "控制血压",           3),
    ("控制心率",     "控制心率",           3),
    ("抗心律失常",   "抗心律失常",         3),
    ("改善心功能",   "改善心功能",         3),
    ("正性肌力",     "正性肌力强心",       3),
    ("扩冠",         "扩冠缓解心绞痛",     3),
    # 4 利尿（注意：渗透性利尿归入降颅压，在第10组，需排在"利尿"前面检查）
    ("渗透性利尿",   "降低颅内压",         4),
    ("利尿",         "利尿消肿",           4),
    # 5 血糖
    ("降糖",         "控制血糖",           5),
    ("血糖",         "控制血糖",           5),
    # 6 保肝/胆
    ("保肝",         "保肝降酶",           6),
    ("胆汁淤积",     "改善胆汁淤积",       6),
    # 7 抑酸/消化
    ("抑酸",         "抑酸护胃",           7),
    ("护胃",         "护胃",               7),
    ("止吐",         "止吐",               7),
    ("平喘",         "平喘止咳",           7),
    ("祛痰",         "祛痰",               7),
    ("稀化痰",       "祛痰",               7),
    ("痰液",         "祛痰",               7),
    # 8 营养支持
    ("白蛋白",       "纠正低蛋白血症",     8),
    ("氨基酸",       "静脉营养支持",       8),
    ("维生素",       "维生素补充",         8),
    ("营养",         "营养支持",           8),
    # 9 补液/电解质
    ("补钾",         "纠正低钾血症",       9),
    ("低钾",         "纠正低钾血症",       9),
    ("补钙",         "补充钙剂",           9),
    ("补镁",         "补充镁剂",           9),
    ("酸中毒",       "纠正代谢性酸中毒",   9),
    ("补液",         "补液支持",           9),
    # 10 其他
    ("止血",         "止血治疗",           10),
    ("降颅压",       "降低颅内压",         10),
    ("渗透性脱水",   "降低颅内压",         10),
    ("渗透性利尿",   "降低颅内压",         10),
    ("糖皮质激素",   "糖皮质激素治疗",     10),
    ("升白",         "升白细胞",           10),
    ("抗抑郁",       "抗抑郁治疗",         10),
    ("抗焦虑",       "抗焦虑治疗",         10),
    ("抗癫痫",       "抗癫痫治疗",         10),
    ("抗惊厥",       "抗癫痫治疗",         10),
    ("呼吸兴奋",     "兴奋呼吸中枢",       10),
    ("升压",         "升压治疗",           10),
    ("改善食欲",     "改善食欲",           10),
    ("含漱",         "口腔护理",           10),
    ("固龈",         "口腔护理",           10),
    ("甲状腺",       "甲状腺治疗",         10),
    ("稳定情绪",     "抗癫痫治疗",         10),
    ("他汀",         "调脂治疗",           10),
    ("调脂",         "调脂治疗",           10),
    ("降低LDL",      "调脂治疗",           10),
    ("益气健脾",     "益气健脾",           0),
    ("养血安神",     "益气健脾",           0),
    ("解热镇痛",     "解热镇痛抗炎",       10),
    ("非甾体抗炎",   "解热镇痛抗炎",       10),
    ("凝血",         "纠正凝血功能障碍",   10),
]

# 用于出院小结的药名缩略（去除常见剂型后缀，使输出更简洁）
_DOSAGE_FORM_SUFFIXES = re.compile(
    r"(注射液|注射用|肠溶片|缓释片|分散片|口服液|口服混悬液|混悬液|颗粒剂"
    r"|片剂?|胶囊?|缓释胶囊|合剂|糖浆|滴丸|散剂|栓剂?|溶液"
    r"|滴眼液|喷雾剂|贴片|软膏|乳膏|注射用粉针)$"
)


class ParsedOrder:
    """解析后的医嘱对象"""
    def __init__(self, drug, dose, freq, route, clinical_use=""):
        self.drug = drug          # 药物名
        self.dose = dose          # 剂量（如 100mg）
        self.freq = freq          # 频次（如 qd）
        self.route = route        # 途径（如 po）
        self.clinical_use = clinical_use

    def to_inline(self):
        """行内格式：药名 剂量 频次 途径  临床用途"""
        parts = [self.drug, self.dose, self.freq, self.route]
        base = " ".join(p for p in parts if p).strip()
        if self.clinical_use:
            return base + "  " + self.clinical_use
        return base

    def to_segment(self):
        """段落格式：药名+剂量+空格+频次+空格+途径+临床用途（紧接无空格）"""
        # 药名和剂量紧贴，频次途径之间有空格
        head = (self.drug or "") + (self.dose or "")
        tail_parts = [p for p in [self.freq, self.route] if p]
        if tail_parts:
            base = head + " " + " ".join(tail_parts)
        else:
            base = head
        if self.clinical_use:
            return base + self.clinical_use
        return base


class OrderProcessor:
    """医嘱处理引擎"""

    def __init__(self):
        self.med_df = get_medication_df()
        self.use_map = self._build_use_map(self.med_df)

    def _build_use_map(self, df):
        """从药物数据库构建用途映射"""
        mapping = {}
        if df is None or df.empty:
            return mapping
        # 找到药名列和用途列
        name_col = None
        use_col = None
        for c in df.columns:
            c_str = str(c)
            if any(k in c_str for k in ["ChineseName", "中文名", "药品名", "名称", "药物名"]):
                if name_col is None:
                    name_col = c
            if any(k in c_str for k in ["ClinicalDescription", "临床描述", "用途", "功效", "适应"]):
                if use_col is None:
                    use_col = c
        if name_col is None or use_col is None:
            return mapping
        for _, row in df.iterrows():
            name = str(row.get(name_col, "")).strip()
            use = str(row.get(use_col, "")).strip()
            if name and use and use.lower() != "nan":
                mapping[name.lower()] = use
        return mapping

    @staticmethod
    def _clean_use(text):
        """清洗临床用途描述：去除前置路径标签、模板占位符、多余句号"""
        if not text:
            return text
        # 去除 {data} 等模板占位符
        text = re.sub(r"\{[^}]*\}", "", text)
        # 去除 "iv " / "im " 等路径前缀（来自数据库的脏数据）
        text = re.sub(r"^(?:iv|im|ih|po|ivgtt|sc)\s+", "", text, flags=re.I)
        # 去除句尾多余句号
        text = text.strip("。. ")
        # 将"/iv"等路由标注从描述中移除
        text = re.sub(r"\s*/(?:iv|im|ih|po|ivgtt|sc)\b", "", text, flags=re.I)
        # 压缩多余空格
        text = re.sub(r"\s{2,}", " ", text)
        return text.strip()

    def _get_clinical_use(self, drug_name):
        """查询药物临床用途（优先匹配最长的key）"""
        if not drug_name:
            return ""
        # 内置表：第一轮 - key 是 drug_name 的子串（优先最长key）
        best_key = ""
        best_val = ""
        for key, val in BUILTIN_USE.items():
            if key in drug_name:
                if len(key) > len(best_key):
                    best_key = key
                    best_val = val
        if best_val:
            return self._clean_use(best_val)
        # 内置表：第二轮 - drug_name 是 key 的子串（反向模糊匹配）
        for key, val in BUILTIN_USE.items():
            if drug_name in key:
                if len(key) > len(best_key):
                    best_key = key
                    best_val = val
        if best_val:
            return self._clean_use(best_val)
        # 数据库查
        name_lower = drug_name.lower()
        if name_lower in self.use_map:
            return self._clean_use(self.use_map[name_lower])
        best_k = ""
        best_v = ""
        for k, v in self.use_map.items():
            if k and k in name_lower and v:
                if len(k) > len(best_k):
                    best_k = k
                    best_v = v
        if best_v:
            return self._clean_use(best_v)
        return ""

    @staticmethod
    def _strip_doses(text):
        """从文本中移除所有剂量模式，用于后续频次/途径识别"""
        t = COMPOUND_DOSE_RE.sub(" ", text)
        t = DOSE_RE.sub(" ", t)
        t = DOSE_RE_NOBB.sub(" ", t)
        t = DOSE_CN_RE.sub(" ", t)
        return t

    @staticmethod
    def _find_freq(text):
        """从文本中提取频次"""
        # 中文频次（先匹配长的）
        for cn_freq in sorted(
            [k for k in FREQ_MAP if any("\u4e00" <= c <= "\u9fff" for c in k)],
            key=len, reverse=True
        ):
            if cn_freq in text:
                return FREQ_MAP[cn_freq]
        # 英文频次（单词边界）
        for en_freq in sorted(
            [k for k in FREQ_MAP if all(c.isascii() for c in k)],
            key=len, reverse=True
        ):
            if re.search(r"(?<![A-Za-z])" + re.escape(en_freq) + r"(?![A-Za-z])", text, re.I):
                return FREQ_MAP[en_freq]
        return ""

    @staticmethod
    def _find_route(text):
        """从文本中提取给药途径"""
        # 中文途径（先匹配长的）
        for k in ROUTE_CN_KEYS:
            if k in text:
                return ROUTE_MAP[k]
        # 英文途径
        for k in ROUTE_EN_KEYS:
            if re.search(r"(?<![A-Za-z])" + re.escape(k) + r"(?![A-Za-z])", text, re.I):
                return ROUTE_MAP[k]
        return ""

    @staticmethod
    def _find_dose(text):
        """从文本中提取剂量（返回第一个匹配）"""
        # 优先匹配复合制剂剂量（如 80mg:5mg）
        m = COMPOUND_DOSE_RE.search(text)
        if m:
            return "{0}{1}:{2}{3}".format(
                m.group("num1"), m.group("unit1"),
                m.group("num2"), m.group("unit2"),
            )
        # 标准剂量（带词界）
        m = DOSE_RE.search(text)
        if m:
            return m.group("num") + m.group("unit")
        # 无词界版本（处理 10mgqdpo 等无空格写法）
        m = DOSE_RE_NOBB.search(text)
        if m:
            return m.group(1) + m.group(2)
        # 中文单位
        m = DOSE_CN_RE.search(text)
        if m:
            num = m.group("num")
            cn_unit = m.group("unit")
            return num + CN_UNIT_MAP.get(cn_unit, cn_unit)
        return ""

    @staticmethod
    def _find_dose_last(text):
        """从文本中提取剂量（返回最后一个匹配，用于bracket_text避免规格干扰）"""
        if not text:
            return ""
        # 复合制剂优先
        m = COMPOUND_DOSE_RE.search(text)
        if m:
            return "{0}{1}:{2}{3}".format(
                m.group("num1"), m.group("unit1"),
                m.group("num2"), m.group("unit2"),
            )
        # 收集所有标准剂量匹配，取最后一个
        all_matches = list(DOSE_RE.finditer(text))
        if not all_matches:
            all_matches = list(DOSE_RE_NOBB.finditer(text))
        if all_matches:
            last = all_matches[-1]
            try:
                return last.group("num") + last.group("unit")
            except IndexError:
                return last.group(1) + last.group(2)
        # 中文单位
        m = DOSE_CN_RE.search(text)
        if m:
            num = m.group("num")
            cn_unit = m.group("unit")
            return num + CN_UNIT_MAP.get(cn_unit, cn_unit)
        return ""

    def _parse_single_order(self, raw):
        """解析单条医嘱，返回 ParsedOrder"""
        text = raw.strip()
        if not text:
            return None

        # 1. 提取括号内容备用
        bracket_contents = re.findall(r"[（(]([^）)]*)[）)]", text)
        bracket_text = " ".join(bracket_contents)

        # 2. 去括号后去剂量，得到纯文本（用于频次/途径识别，避免"qdpo"粘连问题）
        work = re.sub(r"[（(][^）)]*[）)]", " ", text)
        work_nd = COMPOUND_DOSE_RE.sub(" ", work)
        work_nd = DOSE_RE.sub(" ", work_nd)
        work_nd = DOSE_RE_NOBB.sub(" ", work_nd)
        work_nd = DOSE_CN_RE.sub(" ", work_nd)

        # 3. 提取剂量（原始文本，括号内优先；取最后匹配避免规格干扰）
        dose = self._find_dose_last(bracket_text) or self._find_dose(text)

        # 4. 提取频次/途径（去剂量后文本中识别更准确）
        bracket_text_nd = self._strip_doses(bracket_text)
        freq = self._find_freq(work_nd) or self._find_freq(bracket_text_nd)
        route = self._find_route(work_nd) or self._find_route(bracket_text_nd)

        # 5. 若仍未识别，尝试频次+途径连写（如 qdpo, q12hiv）
        if not freq or not route:
            m = FREQ_ROUTE_JOINED_RE.search(work_nd)
            if m:
                if not freq:
                    freq = FREQ_MAP.get(m.group("freq").lower(), m.group("freq").lower())
                if not route:
                    route = ROUTE_MAP.get(m.group("route").lower(), m.group("route").lower())

        # 6. 提取药名：从去剂量文本开始，逐步移除非药名成分
        drug = work_nd
        # 移除频次+途径连写
        drug = FREQ_ROUTE_JOINED_RE.sub(" ", drug)
        # 移除中文频次词
        for cn_freq in sorted(
            [k for k in FREQ_MAP if any("\u4e00" <= c <= "\u9fff" for c in k)],
            key=len, reverse=True
        ):
            drug = drug.replace(cn_freq, " ")
        # 移除英文频次词
        for en_freq in sorted(
            [k for k in FREQ_MAP if all(c.isascii() for c in k)],
            key=len, reverse=True
        ):
            drug = re.sub(
                r"(?<![A-Za-z])" + re.escape(en_freq) + r"(?![A-Za-z])",
                " ", drug, flags=re.I
            )
        # 移除中文途径词
        for k in ROUTE_CN_KEYS:
            drug = drug.replace(k, " ")
        # 移除英文途径词
        for k in ROUTE_EN_KEYS:
            drug = re.sub(
                r"(?<![A-Za-z])" + re.escape(k) + r"(?![A-Za-z])",
                " ", drug, flags=re.I
            )
        # 移除包装数量（N片/粒/瓶等）
        drug = re.sub(r"\d+\s*(?:片|粒|袋|支|瓶|盒|包|枚|丸|vial)\b", " ", drug, flags=re.I)
        # 清理杂项符号（包括全角/半角方括号）
        drug = re.sub(r"[\[\]］［\s，,；;:：\+＋]+", " ", drug).strip()
        drug = drug.strip(" -")

        return ParsedOrder(drug, dose, freq, route, self._get_clinical_use(drug))

    def _split_orders(self, text):
        """将医嘱文本分割为单条列表"""
        t = (text or "").strip()
        # 移除标题前缀
        t = re.sub(r"^\s*今日医嘱调整\s*[:：]\s*", "", t)
        # 统一全角空格
        t = t.replace("\u3000", " ")
        # HIS 导出常见两种形态：分号连续大段，或每行一条。若有分号，
        # 换行多半只是 OCR/复制换行，先合并；若没有分号，则保留换行
        # 作为候选分隔，后面再处理续行。
        has_semicolon = "；" in t or ";" in t
        if has_semicolon:
            t = t.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
        # 移除采购分类前缀
        t = re.sub(r"（\s*(?:国|市|谈)\s*）", "", t)
        # 移除无意义括号注释
        for kw in ["基", "带量", "带", "健康"]:
            t = re.sub(r"（\s*{0}\s*）".format(kw), "", t)
        # 移除厂家括号
        t = re.sub(
            r"（\s*(?:双鹤|齐都|华阳|信谊|长征|永康|白云山|意大利)\s*）", "", t
        )
        # 移除规格标注括号（如 (0.5g)、(10ml)、(C6-24)、(C6～24)、(12)）
        t = re.sub(
            r"（\s*(?:\d+(?:\.\d+)?(?:mg|g|ml|mL)\s*|C\d+[～\-]\d+|东信|\d+)\s*）",
            "", t, flags=re.I
        )
        # 移除 (价高) (250m) (10m) 等标注
        t = re.sub(r"（\s*价高\s*）", "", t)
        t = re.sub(r"（\s*\d+m\s*）", "", t)
        if has_semicolon:
            parts = re.split(r"[;；]+", t)
        else:
            parts = self._split_newline_orders(t)
        return [p.strip() for p in parts if p.strip()]

    def _split_newline_orders(self, text):
        """Split order text when the paste uses one order per line."""
        lines = [x.strip() for x in re.split(r"\r?\n+", text or "") if x.strip()]
        if not lines:
            return []
        parts = []
        current = ""
        for line in lines:
            if current and self._looks_like_order_continuation(line):
                current = current + " " + line
                continue
            if current:
                parts.append(current)
            current = line
        if current:
            parts.append(current)
        return parts

    @staticmethod
    def _looks_like_order_continuation(line):
        """Dose/frequency-only wrapped lines should stay with the prior order."""
        compact = re.sub(r"\s+", "", line or "")
        if re.match(r"^[（(](?:国|市|谈|带|基|健康|齐都|双鹤|信谊|华阳|白云山)", compact):
            return False
        if not re.match(r"^[（(]?\d", compact) and not re.match(
            r"^(?:qd|bid|tid|qid|q\d+h|md|st|静脉点滴|静脉滴注|静推|口服|肌肉注射|皮下注射)",
            compact,
            flags=re.I,
        ):
            return False
        has_drug_form = re.search(r"(注射液|注射用|片|胶囊|颗粒|合剂|混悬液|口服液|栓|乳剂)", compact)
        has_route_freq = re.search(r"(静脉点滴|静脉滴注|静推|口服|肌肉注射|皮下注射|外用|q\d+h|qd|bid|tid|qn|md|st)", compact, re.I)
        has_dose = re.search(r"\d+(?:\.\d+)?\s*(?:mg|g|ml|mL|U|IU|万U)", compact, re.I)
        return bool(has_route_freq and has_dose and not has_drug_form and len(compact) < 40)

    def _is_solvent(self, drug, dose):
        """判断是否为溶媒（静脉用液体）"""
        if not drug:
            return False
        # 排除治疗性大液体（虽然名称含溶媒关键词但不是溶媒）
        non_solvent_keywords = [
            "白蛋白", "脂肪乳", "氨基酸", "亚胺培南", "莫西沙星",
            "甘油果糖", "复方电解质", "甘露醇",
        ]
        if any(kw in drug for kw in non_solvent_keywords):
            return False
        solvent_keywords = [
            "氯化钠注射液", "葡萄糖注射液", "葡萄糖氯化钠注射液",
            "乳酸钠林格", "林格液", "灭菌注射用水",
            "NS", "GS", "GNS", "NaCl",
        ]
        return any(kw.lower() in drug.lower() for kw in solvent_keywords)

    def _is_independent_infusion(self, drug):
        """判断是否为独立输液（不应被前面的溶媒吞入，也不吞入后续药物）"""
        if not drug:
            return False
        independent_keywords = [
            "白蛋白", "脂肪乳",
            "复方电解质", "甘油果糖",
            "亚胺培南", "莫西沙星氯化钠",
            "甘露醇",
        ]
        return any(kw in drug for kw in independent_keywords)

    def _is_fat_emulsion(self, drug):
        """判断是否为脂肪乳注射液"""
        if not drug:
            return False
        return "脂肪乳" in drug

    def _is_infusion_route(self, route):
        """是否为静脉给药途径（滴注或推注）"""
        return route in ("静脉滴注", "ivgtt", "静脉点滴", "iv", "静推")

    @staticmethod
    def _is_drip_route(route):
        """是否为静脉滴注途径（不含静推）"""
        return route in ("静脉滴注", "ivgtt", "静脉点滴")

    @staticmethod
    def _is_push_route(route):
        """是否为静脉推注途径"""
        return route in ("静推", "iv")

    @staticmethod
    def _normalize_drug_key(drug):
        """将药名标准化为比较用的key（去除盐酸/注射液/片等修饰词）"""
        if not drug:
            return ""
        key = drug
        # 对于合并条目（含 " + "），提取所有非溶媒药物名拼接为key
        if " + " in key:
            _solvent_kw = ("氯化钠注射液", "葡萄糖注射液", "葡萄糖氯化钠",
                           "灭菌注射用水", "NS ", "GS ")
            parts = [p.strip() for p in key.split(" + ")]
            real = [p for p in parts if not any(kw in p for kw in _solvent_kw)]
            if real:
                # 去除剂量部分，只留药名
                names = []
                for p in real:
                    name = re.sub(r"\s+\d+.*$", "", p).strip()
                    names.append(name)
                key = "+".join(names)
            else:
                key = parts[0]
        # 去除常见前缀
        key = re.sub(r"^(?:盐酸|硫酸|富马酸|醋酸|注射用|复方)", "", key)
        # 去除常见后缀
        key = re.sub(r"(?:注射液|片|胶囊|口服混悬液|混悬液|合剂|栓|颗粒|缓释片|肠溶片)$", "", key)
        # 去除括号内容
        key = re.sub(r"[（(][^）)]*[）)]", "", key)
        return key.strip()

    def _dedup_orders(self, parsed_list):
        """
        去重逻辑：
        - 同药物同剂量同途径：md条目有对应长期医嘱 → 删除md条目
        - 同药物同途径不同剂量：保留两条，后一条标注剂量变更
        - 完全重复的条目：只保留一个
        """
        from collections import OrderedDict

        # 按 (标准化药名, 途径大类) 分组，避免不同途径的误合并
        def _route_class(route):
            if route in ("po", "口服"):
                return "oral"
            if route in ("静脉滴注", "ivgtt", "静脉点滴"):
                return "ivgtt"
            if route in ("静推", "iv"):
                return "ivpush"
            if route in ("im", "肌肉注射"):
                return "im"
            if route in ("外用",):
                return "external"
            return route or "unknown"

        groups = OrderedDict()  # (drug_key, route_class) -> list of (index, po)
        for idx, po in enumerate(parsed_list):
            key = self._normalize_drug_key(po.drug)
            if not key:
                key = po.drug
            rc = _route_class(po.route)
            gk = (key, rc)
            if gk not in groups:
                groups[gk] = []
            groups[gk].append((idx, po))

        remove_indices = set()
        dose_change_notes = {}  # index -> note string

        for gk, items in groups.items():
            if len(items) <= 1:
                continue

            # 分离 md 条目和长期医嘱条目
            md_items = [(idx, po) for idx, po in items if po.freq == "md"]
            long_items = [(idx, po) for idx, po in items if po.freq != "md"]

            # 同药物同剂量的md条目：如果有对应长期医嘱，删除md
            for md_idx, md_po in md_items:
                has_matching_long = False
                for lt_idx, lt_po in long_items:
                    if md_po.dose == lt_po.dose:
                        has_matching_long = True
                        break
                if has_matching_long:
                    remove_indices.add(md_idx)
                elif long_items:
                    # md没有同剂量长嘱但有其他长嘱 → 删除md（剂量变更由长嘱体现）
                    remove_indices.add(md_idx)

            # 同药物同途径不同剂量：标注剂量变更（仅对长嘱）
            # 跳过溶媒/辅料类药物的剂量变更检测（它们在不同组中剂量不同是正常的）
            _skip_dose_change = ("氯化钠", "葡萄糖", "灭菌注射用水", "注射用水", "氯化钾")
            drug_key = gk[0]
            should_check_dose = not any(kw in drug_key for kw in _skip_dose_change)
            if should_check_dose:
                kept_long = [(idx, po) for idx, po in long_items if idx not in remove_indices]
                unique_doses = []
                seen_doses = set()
                for idx, po in kept_long:
                    if po.dose and po.dose not in seen_doses:
                        seen_doses.add(po.dose)
                        unique_doses.append((idx, po.dose))

                if len(unique_doses) >= 2:
                    prev_dose = unique_doses[0][1]
                    for k in range(1, len(unique_doses)):
                        cur_idx, cur_dose = unique_doses[k]
                        note = "（剂量调整：{0}→{1}，根据前期治疗效果调整）".format(
                            prev_dose, cur_dose
                        )
                        dose_change_notes[cur_idx] = note
                        prev_dose = cur_dose

        # 去除完全重复的条目（同药名+同剂量+同频次+同途径）
        seen_full = set()
        for idx, po in enumerate(parsed_list):
            if idx in remove_indices:
                continue
            sig = (self._normalize_drug_key(po.drug), po.dose, po.freq, po.route)
            if sig in seen_full:
                remove_indices.add(idx)
            else:
                seen_full.add(sig)

        # 构建去重后的列表
        result = []
        for idx, po in enumerate(parsed_list):
            if idx in remove_indices:
                continue
            if idx in dose_change_notes:
                po.clinical_use = dose_change_notes[idx] + po.clinical_use
            result.append(po)

        return result

    def parse_orders_structured(self, order_text):
        """把医嘱原文解析为结构化列表（不做合并、不做去重、不做格式化）。

        为病程对比、会话快照保存等新功能提供稳定的中间产物；
        process_orders_text 的既有输出格式不受其影响。
        """
        from core.models import StructuredOrder

        result = []
        raw_parts = self._split_orders(order_text)
        for raw in raw_parts:
            po = self._parse_single_order(raw)
            if not po or not po.drug:
                continue
            result.append(StructuredOrder(
                drug=po.drug or "",
                dose=po.dose or "",
                freq=po.freq or "",
                route=po.route or "",
                clinical_use=po.clinical_use or "",
                raw=raw,
            ))
        return result

    def process_orders_text(self, order_text, mode="首程"):
        """
        处理医嘱文本，支持双输出模式。
        mode: "首程" -> 逐条编号格式
              "首主治" / "首主任" -> 一段式汇总格式
        """
        raw_parts = self._split_orders(order_text)
        if not raw_parts:
            return "今日医嘱调整：（无有效医嘱）"

        # 解析所有条目
        parsed_list = []
        for raw in raw_parts:
            po = self._parse_single_order(raw)
            if po and po.drug:
                parsed_list.append(po)

        if not parsed_list:
            return "今日医嘱调整：（未能识别医嘱内容，请检查输入格式）"

        # 过滤无意义的独立溶媒（缺剂量或缺途径的纯溶媒条目）
        parsed_list = [
            po for po in parsed_list
            if not (self._is_solvent(po.drug, po.dose) and (not po.dose or not po.route))
        ]

        # 过滤灭菌注射用水外用条目（一般用于氧气瓶加水等，无临床意义）
        parsed_list = [
            po for po in parsed_list
            if not ("灭菌注射用水" in po.drug and po.route == "外用")
        ]

        # 合并溶媒+添加剂（必须在去重之前，否则溶媒md被去掉导致添加剂脱离）
        combined = self._combine_infusions(parsed_list)

        # 去重：移除md重复，标注剂量变更（在合并之后执行）
        combined = self._dedup_orders(combined)

        if mode == "首程":
            return self._format_shouchi(combined)
        elif mode == "出院小结":
            return self._format_summary(combined)
        else:
            return self._format_paragraph(combined)

    def _combine_infusions(self, parsed_list):
        """合并静脉滴注溶媒和添加剂"""
        result = []
        i = 0
        while i < len(parsed_list):
            po = parsed_list[i]

            # 独立输液（白蛋白等）：直接输出，不合并
            if self._is_independent_infusion(po.drug) and not self._is_fat_emulsion(po.drug):
                result.append(po)
                i += 1
                continue

            # 脂肪乳特殊处理：可与紧跟的氯化钾（同为静脉点滴）合并
            if self._is_fat_emulsion(po.drug):
                j = i + 1
                if j < len(parsed_list):
                    nxt = parsed_list[j]
                    if ("氯化钾" in nxt.drug
                            and self._is_infusion_route(nxt.route)
                            and self._is_infusion_route(po.route)):
                        base = "{0} {1}".format(po.drug, po.dose).strip()
                        addon = "{0} {1}".format(nxt.drug, nxt.dose).strip()
                        freq = po.freq or nxt.freq
                        route = po.route or nxt.route
                        uses = []
                        if po.clinical_use:
                            uses.append(po.clinical_use)
                        if nxt.clinical_use:
                            uses.append(nxt.clinical_use)
                        use_parts = []
                        seen = set()
                        for u in uses:
                            for sub in re.split(r"[，,、/；;]+", u):
                                sub = sub.strip()
                                if sub and sub not in seen:
                                    seen.add(sub)
                                    use_parts.append(sub)
                        combined_use = "、".join(use_parts)
                        combined_po = ParsedOrder(
                            base + " + " + addon, "", freq, route, combined_use
                        )
                        result.append(combined_po)
                        i = j + 1
                        continue
                result.append(po)
                i += 1
                continue

            # 常规溶媒合并逻辑
            if self._is_infusion_route(po.route) and self._is_solvent(po.drug, po.dose):
                base = "{0} {1}".format(po.drug, po.dose).strip()
                addons = []
                uses = []
                freq = po.freq
                route = po.route
                # 确定溶媒的途径类别（滴注 or 推注），addon必须匹配
                base_is_drip = self._is_drip_route(po.route)
                base_is_push = self._is_push_route(po.route)
                j = i + 1
                while j < len(parsed_list):
                    nxt = parsed_list[j]
                    # 下一项是溶媒 → 停止
                    if self._is_solvent(nxt.drug, nxt.dose):
                        break
                    # 下一项是独立输液（白蛋白/脂肪乳）→ 停止
                    if self._is_independent_infusion(nxt.drug) or self._is_fat_emulsion(nxt.drug):
                        break
                    # 下一项途径为空 → 不确定是否同组，停止
                    if not nxt.route:
                        break
                    # 下一项途径不是静脉途径 → 停止
                    if not self._is_infusion_route(nxt.route):
                        break
                    # 途径类别必须匹配：滴注配滴注，推注配推注
                    nxt_is_drip = self._is_drip_route(nxt.route)
                    nxt_is_push = self._is_push_route(nxt.route)
                    if base_is_drip and not nxt_is_drip:
                        break
                    if base_is_push and not nxt_is_push:
                        break
                    addon = "{0} {1}".format(nxt.drug, nxt.dose).strip()
                    addons.append(addon)
                    if nxt.clinical_use:
                        uses.append(nxt.clinical_use)
                    if not freq and nxt.freq:
                        freq = nxt.freq
                    j += 1

                if addons:
                    drug_text = " + ".join([base] + addons)
                    use_parts = []
                    seen = set()
                    for u in uses:
                        for sub in re.split(r"[，,、/；;]+", u):
                            sub = sub.strip()
                            if sub and sub not in seen:
                                seen.add(sub)
                                use_parts.append(sub)
                    combined_use = "、".join(use_parts)
                    combined_po = ParsedOrder(drug_text, "", freq, route, combined_use)
                    result.append(combined_po)
                    i = j
                    continue

            result.append(po)
            i += 1
        return result

    def _format_shouchi(self, combined_list):
        """首程格式：逐条编号"""
        CIRCLE_NUMS = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩",
                       "⑪", "⑫", "⑬", "⑭", "⑮", "⑯", "⑰", "⑱", "⑲", "⑳"]
        lines = ["今日医嘱调整："]
        for idx, po in enumerate(combined_list):
            num = CIRCLE_NUMS[idx] if idx < len(CIRCLE_NUMS) else "{0}.".format(idx + 1)
            lines.append("{0} {1}".format(num, po.to_inline()))
        return "\n".join(lines)

    def _format_paragraph(self, combined_list):
        """首主治/首主任格式：一段式汇总"""
        segments = []
        for po in combined_list:
            segments.append(po.to_segment())

        count = len(combined_list)
        body = "，".join(segments)
        result = "今日医嘱调整：{0}，共{1}项医嘱。".format(body, count)
        return result

    # ── 出院小结/病程总结 辅助方法 ────────────────────────────

    @staticmethod
    def _summarize_use(clinical_use, drug_name):
        """
        根据临床用途文本，返回 (优先级, 简洁短语)。
        优先级越小在出院小结中越靠前输出。
        """
        combined = (drug_name or "") + " " + (clinical_use or "")
        for kw, phrase, priority in SUMMARY_PHRASE_MAP:
            if kw in combined:
                return priority, phrase
        return 99, ""

    @staticmethod
    def _shorten_drug_name(name):
        """去除剂型后缀，使药名更简洁（用于出院小结）"""
        # 对于 IV 合并条目（含 " + "），只取最后一个非溶媒药名
        parts = [p.strip() for p in name.split(" + ")]
        # 移除纯溶媒部分（氯化钠/葡萄糖 + 体积描述）
        _solvent_kw = ("氯化钠注射液", "葡萄糖注射液", "葡萄糖氯化钠",
                       "乳酸钠林格", "林格液", "灭菌注射用水", "NS ", "GS ")
        real_parts = [p for p in parts if not any(kw in p for kw in _solvent_kw)]
        if not real_parts:
            real_parts = parts  # 全是溶媒则保留原名
        # 取第一个真实药物并缩短
        short = real_parts[0]
        # 去除括号内内容
        short = re.sub(r"[（(][^）)]*[）)]", "", short).strip()
        # 去除剂型后缀
        short = _DOSAGE_FORM_SUFFIXES.sub("", short).strip()
        # 去除尾随数量/剂量（如 "1g", "250ml"）
        short = re.sub(r"\s+\d+.*$", "", short).strip()
        # 去除复方命名中的尾部溶媒名（如"盐酸莫西沙星氯化钠" → "莫西沙星"）
        if "氯化钠" in short and short != "氯化钠":
            short = short.replace("氯化钠", "").strip()
        # 去除常见盐基前缀（盐酸、硫酸等）使药名更简洁
        short = re.sub(r"^(?:盐酸|硫酸|富马酸|醋酸|重酒石酸)", "", short).strip()
        # 清理残留的分隔符
        short = short.strip("/／ -")
        return short or real_parts[0]

    def _collect_summary_items(self, combined_list):
        """
        从合并后的医嘱列表提取用于出院小结的 (优先级, 短语, 简洁药名) 列表。
        纯溶媒（无临床意义）跳过；相同短语的多个药物后续会合并。
        """
        items = []
        _pure_solvents = ("氯化钠注射液", "葡萄糖注射液", "葡萄糖氯化钠",
                          "乳酸钠林格", "林格液")
        # 始终跳过的辅料
        _always_skip = ("灭菌注射用水",)
        for po in combined_list:
            if not po.drug:
                continue
            # 辅料始终跳过
            if any(kw in po.drug for kw in _always_skip):
                continue
            # 纯溶媒（standalone）跳过
            if any(kw in po.drug for kw in _pure_solvents) and not po.clinical_use:
                continue
            priority, phrase = self._summarize_use(po.clinical_use, po.drug)
            short_name = self._shorten_drug_name(po.drug)
            items.append((priority, phrase, short_name))
        return items

    def _format_summary(self, combined_list):
        """
        出院小结/病程总结格式：
        按临床优先级排序，中医药物优先，同类药物合并。
        输出：治疗上先后予[药A益气扶正]，[药B、药C利尿消肿]，...。
        """
        items = self._collect_summary_items(combined_list)
        if not items:
            return "治疗上暂无用药记录。"

        # 按 (priority, phrase) 排序
        items.sort(key=lambda x: (x[0], x[1]))

        # 合并相同 (priority, phrase) 的药名
        groups = []  # list of (phrase, [names])
        i = 0
        while i < len(items):
            pri, phrase, name = items[i]
            names = [name]
            j = i + 1
            while j < len(items) and items[j][0] == pri and items[j][1] == phrase:
                if items[j][2] not in names:
                    names.append(items[j][2])
                j += 1
            groups.append((phrase, names))
            i = j

        # 生成各段："药名A、药名B短语" 或 "药名（无短语时单独列出）"
        segments = []
        for phrase, names in groups:
            names_str = "、".join(names)
            if phrase:
                segments.append(names_str + phrase)
            else:
                segments.append(names_str)

        body = "，".join(segments)
        return "治疗上先后予" + body + "。"
