"""
中药处方分析模块 - TCM Prescription Analyzer
实现四层查找策略，提升药物识别率
兼容Python 3.8 / Win7
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

try:
    from ..utils.tcm_normalizer import parse_prescription, _ALIAS_MAP, _PROCESSING_PREFIXES
    from ..utils.db_loader import get_tcm_effect_df, get_tcm_ext_df, get_tcm_formula_df
except (ImportError, ValueError):
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from utils.tcm_normalizer import parse_prescription, _ALIAS_MAP, _PROCESSING_PREFIXES
    from utils.db_loader import get_tcm_effect_df, get_tcm_ext_df, get_tcm_formula_df


def _to_single_paragraph(segments):
    """将多个段落合并为一段"""
    parts = [s.strip(" ，。.;,\n\t") for s in segments if s and s.strip()]
    text = "，".join(parts)
    text = re.sub(r"\s+", " ", text)
    text = text.replace("\n", " ")
    if text and not text.endswith("。"):
        text += "。"
    return text


class TCMAnalyzer:
    """中药处方分析器，使用四层查找策略"""

    def __init__(self):
        # 载入功效库
        self.herb_df = get_tcm_effect_df()
        if not self.herb_df.empty:
            # 标准化列名
            col_map = {}
            for c in self.herb_df.columns:
                if "药物名称" in str(c) or "名称" in str(c):
                    col_map[c] = "name"
                elif "功效" in str(c) or "主治" in str(c):
                    col_map[c] = "effect"
            if col_map:
                self.herb_df = self.herb_df.rename(columns=col_map)

        # 载入扩展库（炮制品）
        self.ext_df = get_tcm_ext_df()
        if self.ext_df is not None and not self.ext_df.empty:
            col_map = {}
            for c in self.ext_df.columns:
                if "药物名称" in str(c) or "名称" in str(c):
                    col_map[c] = "name"
                elif "功效" in str(c) or "主治" in str(c):
                    col_map[c] = "effect"
            if col_map:
                self.ext_df = self.ext_df.rename(columns=col_map)
        else:
            self.ext_df = None

        # 载入方剂库
        self.formula_df = get_tcm_formula_df()

        # 构建名称->效用 快速索引
        self._name_effect_cache = {}
        self._build_cache()

    def _build_cache(self):
        """预构建所有DB名称到效用的索引"""
        for df in [self.herb_df, self.ext_df]:
            if df is None or df.empty:
                continue
            if "name" not in df.columns or "effect" not in df.columns:
                continue
            for _, row in df.iterrows():
                n = str(row.get("name", "")).strip()
                e = str(row.get("effect", "")).strip()
                if n and e and n not in self._name_effect_cache:
                    self._name_effect_cache[n] = e

    def _search_exact(self, name):
        """第一层：精确匹配"""
        return self._name_effect_cache.get(name)

    def _search_contains(self, name):
        """第二层：包含匹配（双向）"""
        best = None
        best_len = 0
        for db_name, effect in self._name_effect_cache.items():
            # DB名称包含查找名 或 查找名包含DB名称
            if name in db_name or db_name in name:
                # 优先选更长的匹配（更精确）
                if len(db_name) > best_len:
                    best_len = len(db_name)
                    best = effect
        return best

    def _search_alias_reverse(self, name):
        """第三层：反向别名查找（查找名是某DB药名的别名）"""
        # 从别名映射表中找到规范名，再在DB中查找
        canonical = _ALIAS_MAP.get(name)
        if canonical and canonical != name:
            result = self._search_exact(canonical)
            if result:
                return result
            result = self._search_contains(canonical)
            if result:
                return result
        # 也检查反向：某DB药名的别名是查找名
        for alias, canon in _ALIAS_MAP.items():
            if canon == name:
                result = self._search_exact(alias)
                if result:
                    return result
        return None

    def _search_fuzzy(self, name):
        """第四层：模糊匹配（去除常见前缀/后缀后重新尝试）"""
        # 尝试去除炮制前缀
        for prefix in _PROCESSING_PREFIXES:
            if name.startswith(prefix) and len(name) > len(prefix):
                stripped = name[len(prefix):]
                result = self._search_exact(stripped)
                if result:
                    return result
                result = self._search_contains(stripped)
                if result:
                    return result
        # 尝试去除"片"、"段"、"块"等简单后缀
        for suffix in ["片", "段", "块", "粉", "末"]:
            if name.endswith(suffix) and len(name) > len(suffix):
                stripped = name[:-len(suffix)]
                result = self._search_exact(stripped)
                if result:
                    return result
                result = self._search_contains(stripped)
                if result:
                    return result
        return None

    def _find_effect(self, herb_name):
        """四层查找策略"""
        if not herb_name:
            return None

        # 第一层：精确匹配
        result = self._search_exact(herb_name)
        if result:
            return result

        # 第二层：包含匹配（双向）
        result = self._search_contains(herb_name)
        if result:
            return result

        # 第三层：反向别名查找
        result = self._search_alias_reverse(herb_name)
        if result:
            return result

        # 第四层：模糊匹配（去前后缀后再查）
        result = self._search_fuzzy(herb_name)
        if result:
            return result

        return None

    def _match_classic_formula(self, herbs):
        """匹配经典方剂（加权评分算法）"""
        if self.formula_df is None or self.formula_df.empty:
            return None

        # 标准化方剂DF列名
        df = self.formula_df.copy()
        col_aliases = {
            "方剂名称": "name", "名称": "name",
            "组成": "components", "药物组成": "components",
            "功效": "efficacy",
            "方解": "explanation",
            "出处": "source",
        }
        rename = {}
        for c in df.columns:
            for k, v in col_aliases.items():
                if k in str(c):
                    rename[c] = v
                    break
        df = df.rename(columns=rename)

        best = None
        best_score = 0.0
        for _, row in df.iterrows():
            comp = str(row.get("components", ""))
            comp_herbs = []
            for item in comp.replace("、", ",").replace("，", ",").split(","):
                item = item.strip()
                if item:
                    # 去除剂量
                    herb_name = re.sub(
                        r"\d+g|\d+克|\d+两|\d+钱|\d+袋|\d+包|\d+付|\d+枚"
                        r"|\d+个|\d+只|\d+条|\d+片|\d+粒|\d+丸|\d+支|\d+ml|\d+毫升",
                        "", item
                    ).strip()
                    if herb_name:
                        comp_herbs.append(herb_name)

            if not comp_herbs:
                continue

            # 双向匹配评分
            matched_p = sum(1 for h in herbs if any(h in ch or ch in h for ch in comp_herbs if ch))
            matched_f = sum(1 for ch in comp_herbs if any(h in ch or ch in h for h in herbs))

            p_ratio = matched_p / len(herbs) if herbs else 0
            f_ratio = matched_f / len(comp_herbs) if comp_herbs else 0
            score = p_ratio * 0.6 + f_ratio * 0.4 + matched_p * 0.1

            if score > best_score:
                best_score = score
                best = (
                    str(row.get("name", "")),
                    str(row.get("explanation", "") or row.get("efficacy", "")),
                    str(row.get("source", "")),
                )

        # 匹配阈值：至少30%的处方药物被匹配，且绝对数≥3
        if best and best_score >= 0.3 and len(herbs) >= 3:
            return best
        return None

    def analyze(self, prescription_text):
        """分析处方，生成方解"""
        items = parse_prescription(prescription_text)
        herbs = [name for name, _, _ in items]

        found_lines = []
        unknowns = []
        for name, dose, unit in items:
            eff = self._find_effect(name)
            if eff:
                # 取功效第一个词组（逗号或顿号前）
                short = re.split(r"[，、,]", eff)[0].strip()
                found_lines.append("{0}{1}".format(name, short))
            else:
                unknowns.append(name)

        # 经典方剂匹配
        classic = self._match_classic_formula(herbs)
        classic_text = ""
        if classic:
            fname, fexp, source = classic
            if fexp and fexp.strip() and fexp.strip() != "nan":
                src = source.strip() if source.strip() and source.strip() != "nan" else ""
                if src:
                    classic_text = "据{0}{1}：{2}".format(src, fname, fexp.strip())
                else:
                    classic_text = "据{0}：{1}".format(fname, fexp.strip())
            else:
                classic_text = "与{0}相近".format(fname)

        # 汇总功效
        if found_lines:
            effect_set = set()
            for line in found_lines:
                for part in re.split(r"[，、,]", line):
                    part = part.strip()
                    if part:
                        effect_set.add(part)
            effect_sum = "全方共奏" + "、".join(sorted(effect_set)[:5]) + "之效"
        else:
            effect_sum = "全方协同为用"

        segments = []
        if found_lines:
            segments.append("，".join(found_lines))
        if classic_text:
            segments.append(classic_text)
        if effect_sum:
            segments.append(effect_sum)
        if unknowns:
            segments.append("未能识别功效：" + "、".join(unknowns))

        return _to_single_paragraph(segments)
