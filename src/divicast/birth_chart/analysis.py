from __future__ import annotations

from fractions import Fraction
from typing import TYPE_CHECKING

from ..entities.ganzhi import CangganType, Shishen, TwelveZhangsheng
from ..entities.wuxing import Wuxing
from .analysis_enums import Strength, Zhu
from .analysis_models import (
    ChartAnalysis,
    FavorabilityAnalysis,
    GejuAnalysis,
    RootInfo,
    StrengthAnalysis,
    TenGodAnalysis,
    WuxingAnalysis,
)
from .geju import analyze_geju

if TYPE_CHECKING:
    from .details import PillarGroup


class BirthChartAnalyzer:
    """命盘分析器: 读取命盘并依次产出各分析主题结果。"""

    def analyze(self, columns: PillarGroup) -> ChartAnalysis:
        """总分析入口: 按主题顺序填充统一分析结构。"""

        target = ChartAnalysis()
        target.wuxing = self.analyze_wuxing(columns)
        target.ten_god = self.analyze_tengod(columns)
        target.strength = self.analyze_strength(columns)
        target.favorability = self.analyze_favorability(
            columns,
            target.wuxing,
            target.strength,
        )
        target.geju = self.analyze_geju(columns, target)
        return target

    def analyze_wuxing(self, columns: PillarGroup) -> WuxingAnalysis:
        """五行分析主题: 读取命盘并填充五行数量、分值与月令信息。"""

        result = WuxingAnalysis()
        day_master = columns.day.gan
        month_zhi_wuxing = columns.month.zhi.wuxing

        pillars = zip(Zhu, columns, strict=True)

        for pillar_name, zhu in pillars:
            stem_weight = PILLAR_STEM_WEIGHTS[pillar_name]
            stem_element = zhu.gan.wuxing
            result.items[stem_element].count += 1
            result.items[stem_element].score += stem_weight

            branch_weight = PILLAR_BRANCH_WEIGHTS[pillar_name]
            for canggan in zhu.hidden_stems:
                canggan_weight = branch_weight * CANGGAN_WEIGHTS[canggan.role]
                canggan_element = canggan.stem.wuxing
                result.items[canggan_element].count += 1
                result.items[canggan_element].score += canggan_weight
        result.items[month_zhi_wuxing].score += abs(_month_ling_bonus(day_master.wuxing, month_zhi_wuxing))

        result.month_zhi_wuxing = month_zhi_wuxing
        result.total_score = sum((item.score for item in result.items.values()), Fraction(0))
        # 同分沿用五行声明顺序。最旺五行、喜忌分支和格局引用同一次判定。
        result.strongest = max(Wuxing, key=lambda wx: result.items[wx].score)
        return result

    def analyze_tengod(self, columns: PillarGroup) -> TenGodAnalysis:
        """十神分析主题: 读取命盘并填充十神及十神家族分布。"""

        result = TenGodAnalysis()
        pillars = zip(Zhu, columns, strict=True)

        for pillar_name, zhu in pillars:
            stem_weight = PILLAR_STEM_WEIGHTS[pillar_name]
            stem_shishen = zhu.ten_god
            result.scores[stem_shishen] += stem_weight
            result.family_scores[TEN_GOD_FAMILIES[stem_shishen]] += stem_weight

            branch_weight = PILLAR_BRANCH_WEIGHTS[pillar_name]
            for canggan in zhu.hidden_stems:
                canggan_weight = branch_weight * CANGGAN_WEIGHTS[canggan.role]
                canggan_shishen = canggan.ten_god
                family = TEN_GOD_FAMILIES[canggan_shishen]
                result.scores[canggan_shishen] += canggan_weight
                result.family_scores[family] += canggan_weight

        return result

    def analyze_strength(self, columns: PillarGroup) -> StrengthAnalysis:
        """旺衰分析主题: 读取命盘并填充扶抑、通根和日主强弱。"""

        result = StrengthAnalysis()
        day_master = columns.day.gan
        day_master_wuxing = day_master.wuxing
        month_zhi_wuxing = columns.month.zhi.wuxing
        month_ling_family = _family_for_element(day_master_wuxing, month_zhi_wuxing)

        roots: list[RootInfo] = []
        root_score = Fraction(0)
        support_score = Fraction(0)
        opposition_score = Fraction(0)

        pillars = zip(Zhu, columns, strict=True)

        for pillar_name, zhu in pillars:
            stem_weight = PILLAR_STEM_WEIGHTS[pillar_name]
            stem_shishen = zhu.ten_god
            if TEN_GOD_FAMILIES[stem_shishen] in ("比劫", "印星"):
                support_score += stem_weight
            else:
                opposition_score += stem_weight

            phase_weight = ZHANGSHENG_WEIGHTS[zhu.day_master_stage]
            if phase_weight:
                if _is_supportive_element(day_master_wuxing, zhu.zhi.wuxing):
                    support_score += phase_weight * _SUPPORT_FACTOR
                else:
                    opposition_score += phase_weight * _OPPOSITION_FACTOR

            branch_weight = PILLAR_BRANCH_WEIGHTS[pillar_name]
            for canggan in zhu.hidden_stems:
                canggan_weight = branch_weight * CANGGAN_WEIGHTS[canggan.role]
                canggan_element = canggan.stem.wuxing
                canggan_shishen = canggan.ten_god
                family = TEN_GOD_FAMILIES[canggan_shishen]

                if family in ("比劫", "印星"):
                    support_score += canggan_weight
                else:
                    opposition_score += canggan_weight

                if canggan_element == day_master_wuxing:
                    root_value = canggan_weight + phase_weight / 4
                    roots.append(
                        RootInfo(
                            pillar=pillar_name,
                            branch=zhu.zhi,
                            gan=canggan.stem,
                            role=canggan.role,
                            score=root_value,
                        )
                    )
                    root_score += root_value

        month_ling_bonus = _month_ling_bonus(day_master_wuxing, month_zhi_wuxing)
        if month_ling_bonus >= 0:
            support_score += month_ling_bonus
        else:
            opposition_score += abs(month_ling_bonus)

        support_ratio = (
            support_score / (support_score + opposition_score) if (support_score + opposition_score) else Fraction(1, 2)
        )
        strength = _resolve_strength(
            support_ratio=support_ratio,
            month_ling_family=month_ling_family,
            root_score=root_score,
            root_count=len(roots),
        )

        result.day_master_wuxing = day_master_wuxing
        result.month_ling_shishen_family = month_ling_family
        result.support_score = support_score
        result.opposition_score = opposition_score
        result.support_ratio = support_ratio
        result.day_master_has_root = len(roots) > 0
        result.day_master_root_count = len(roots)
        result.day_master_root_score = root_score
        result.day_master_roots = roots
        result.day_master_strength = strength
        return result

    def analyze_favorability(
        self,
        columns: PillarGroup,
        wuxing_analysis: WuxingAnalysis,
        strength_analysis: StrengthAnalysis,
    ) -> FavorabilityAnalysis:
        """喜忌分析主题: 根据旺衰和五行分布填充喜用忌神。"""

        result = FavorabilityAnalysis()
        day_master_wuxing = columns.day.gan.wuxing
        strength = strength_analysis.day_master_strength
        if strength is None:
            return result

        favorable_elements, unfavorable_elements = _recommend_elements(
            day_master_wuxing,
            strength,
            wuxing_analysis,
        )

        result.favorable_elements = favorable_elements
        result.unfavorable_elements = unfavorable_elements
        result.useful_element = favorable_elements[0] if favorable_elements else None
        result.taboo_element = unfavorable_elements[0] if unfavorable_elements else None
        return result

    def analyze_geju(self, columns: PillarGroup, analysis: ChartAnalysis) -> GejuAnalysis:
        """格局分析主题: 读取命盘并填充格局结果。"""

        return analyze_geju(columns, analysis)


# 权重按十进制原值定义，累计、比值和门槛判断均保留精确值，导出时才舍入。
_SUPPORT_FACTOR = Fraction("0.6")
_OPPOSITION_FACTOR = Fraction("0.35")
_ROOT_CAP = Fraction("2.4")

PILLAR_STEM_WEIGHTS = {
    Zhu.YEAR: Fraction("1.0"),
    Zhu.MONTH: Fraction("1.6"),
    Zhu.DAY: Fraction("1.2"),
    Zhu.HOUR: Fraction("1.0"),
}

PILLAR_BRANCH_WEIGHTS = {
    Zhu.YEAR: Fraction("0.8"),
    Zhu.MONTH: Fraction("1.8"),
    Zhu.DAY: Fraction("1.1"),
    Zhu.HOUR: Fraction("0.9"),
}

CANGGAN_WEIGHTS = {
    CangganType.MAIN: Fraction("1.0"),
    CangganType.MIDDLE: Fraction("0.6"),
    CangganType.SECONDARY: Fraction("0.35"),
}

ZHANGSHENG_WEIGHTS = {
    TwelveZhangsheng.ZhangSheng: Fraction("0.9"),
    TwelveZhangsheng.MuYu: Fraction("0.25"),
    TwelveZhangsheng.GuanDai: Fraction("0.45"),
    TwelveZhangsheng.LinGuan: Fraction("1.2"),
    TwelveZhangsheng.DiWang: Fraction("1.5"),
    TwelveZhangsheng.Shuai: Fraction("0.35"),
    TwelveZhangsheng.Bing: Fraction("0.1"),
    TwelveZhangsheng.Si: Fraction("0.0"),
    TwelveZhangsheng.Mu: Fraction("0.55"),
    TwelveZhangsheng.Jue: Fraction("0.0"),
    TwelveZhangsheng.Tai: Fraction("0.3"),
    TwelveZhangsheng.Yang: Fraction("0.35"),
}

TEN_GOD_FAMILIES = {
    Shishen.BiJian: "比劫",
    Shishen.JieCai: "比劫",
    Shishen.ShiShen: "食伤",
    Shishen.ShangGuan: "食伤",
    Shishen.PianCai: "财星",
    Shishen.ZhengCai: "财星",
    Shishen.QiSha: "官杀",
    Shishen.ZhengGuan: "官杀",
    Shishen.PianYin: "印星",
    Shishen.ZhengYin: "印星",
}


def analyze_chart(columns: PillarGroup) -> ChartAnalysis:
    return BirthChartAnalyzer().analyze(columns)


def _resolve_strength(
    support_ratio: Fraction,
    month_ling_family: str,
    root_score: Fraction,
    root_count: int,
) -> Strength:
    # 以百分点表示，避免先把扶助比例舍入。
    score = 100 * support_ratio
    if month_ling_family in ("比劫", "印星"):
        score += 8
    elif month_ling_family in ("财星", "官杀", "食伤"):
        score -= 8

    score += min(root_score, _ROOT_CAP) * 8
    if root_count >= 3:
        score += 5
    elif root_count == 0:
        score -= 5

    if score >= 78:
        return Strength.VERY_STRONG
    if score >= 60:
        return Strength.STRONG
    if score >= 42:
        return Strength.NEUTRAL
    if score >= 26:
        return Strength.WEAK
    return Strength.VERY_WEAK


def _recommend_elements(
    day_master_element: Wuxing,
    strength: Strength,
    wuxing: WuxingAnalysis,
) -> tuple[list[Wuxing], list[Wuxing]]:
    same = day_master_element
    output = day_master_element.generate()
    wealth = day_master_element.restrain()
    officer = _element_that_restrains(day_master_element)
    resource = _element_that_generates(day_master_element)

    if strength in (Strength.STRONG, Strength.VERY_STRONG):
        favorable_pool = [output, wealth, officer]
        unfavorable_pool = [same, resource]
    elif strength in (Strength.WEAK, Strength.VERY_WEAK):
        favorable_pool = [same, resource]
        unfavorable_pool = [output, wealth, officer]
    elif wuxing.strongest in (same, resource):
        favorable_pool = [output, wealth]
        unfavorable_pool = [same, resource]
    else:
        favorable_pool = [resource, same]
        unfavorable_pool = [wealth, officer]

    # 稳定排序，同分保留当前旺衰分支给出的候选顺序。
    def score(element: Wuxing) -> Fraction:
        return wuxing.items[element].score

    return sorted(favorable_pool, key=score), sorted(unfavorable_pool, key=score, reverse=True)


def _family_for_element(day_master: Wuxing, other: Wuxing) -> str:
    if other == day_master:
        return "比劫"
    if other == day_master.generate():
        return "食伤"
    if other == day_master.restrain():
        return "财星"
    if other == _element_that_restrains(day_master):
        return "官杀"
    return "印星"


_MONTH_BONUS = {
    "比劫": Fraction("2.0"),
    "印星": Fraction("1.6"),
    "食伤": Fraction("-1.0"),
    "财星": Fraction("-1.4"),
    "官杀": Fraction("-1.8"),
}


def _month_ling_bonus(day_master: Wuxing, month_element: Wuxing) -> Fraction:
    return _MONTH_BONUS[_family_for_element(day_master, month_element)]


def _is_supportive_element(day_master: Wuxing, branch_element: Wuxing) -> bool:
    return branch_element in (day_master, _element_that_generates(day_master))


def _element_that_generates(target: Wuxing) -> Wuxing:
    return target.next(-1)


def _element_that_restrains(target: Wuxing) -> Wuxing:
    return target.next(-2)
