"""
八字命盘格局计算模块

判断顺序保持现有架构：
1. 特殊格局
2. 专旺格
3. 化气格
4. 从格
5. 正格
6. 软特殊格
7. 普通格局（兜底）
"""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
from typing import TYPE_CHECKING

from ..entities.ganzhi import Dizhi, Shishen, SixtyJiazi, Tiangan, TwelveZhangsheng
from ..entities.wuxing import Wuxing
from .analysis_enums import Geju, Strength
from .analysis_models import ChartAnalysis, GejuAnalysis

if TYPE_CHECKING:
    from .details import PillarGroup


ZHENGGE_MAP = {
    Shishen.ZhengGuan: Geju.ZHENG_GUAN,
    Shishen.QiSha: Geju.QI_SHA,
    Shishen.ZhengCai: Geju.ZHENG_CAI,
    Shishen.PianCai: Geju.PIAN_CAI,
    Shishen.ZhengYin: Geju.ZHENG_YIN,
    Shishen.PianYin: Geju.PIAN_YIN,
    Shishen.ShiShen: Geju.SHI_SHEN,
    Shishen.ShangGuan: Geju.SHANG_GUAN,
    Shishen.BiJian: Geju.BI_JIAN,
    Shishen.JieCai: Geju.JIE_CAI,
}

_JING_LAN_BRANCHES = {Dizhi.Shen, Dizhi.Zi, Dizhi.Chen}
_GOU_CHEN_DAYS = {SixtyJiazi.parse(day) for day in ("戊寅", "戊辰", "戊子", "戊申", "己卯", "己亥", "己未")}

HUA_RULES = {
    (Tiangan.Jia, Tiangan.Ji): (Wuxing.Earth, Geju.HUA_JIA, Geju.HUA_JI),
    (Tiangan.Yi, Tiangan.Geng): (Wuxing.Metal, Geju.HUA_YI, Geju.HUA_GENG),
    (Tiangan.Bing, Tiangan.Xin): (Wuxing.Water, Geju.HUA_BING, Geju.HUA_XIN),
    (Tiangan.Ding, Tiangan.Ren): (Wuxing.Wood, Geju.HUA_DING, Geju.HUA_REN),
    (Tiangan.Wu, Tiangan.Gui): (Wuxing.Fire, Geju.HUA_WU, Geju.HUA_GUI),
}


_ZHUANWANG_MIN_ROOT = Fraction("1.2")
_HUA_MAX_ROOT = Fraction("0.9")
_CONG_MAX_ROOT = Fraction("0.45")

_DAY_HOUR_PATTERNS = {
    (Tiangan.Jia, Dizhi.Hai): Geju.LIU_JIA_QU_QIAN,
    (Tiangan.Yi, Dizhi.Zi): Geju.LIU_YI_SHU_GUI,
    (Tiangan.Xin, Dizhi.Chou): Geju.LIU_YIN_CHAO_YANG,
    (Tiangan.Ren, Dizhi.Yin): Geju.LIU_REN_QU_GEN,
}


def analyze_geju(columns: PillarGroup, analysis: ChartAnalysis) -> GejuAnalysis:
    """按优先级取首个候选，命中分支同时给出判定依据。"""
    return (
        _check_hard_special_geju(columns, analysis)
        or _check_zhuanwang_geju(analysis)
        or _check_huaqigeju(columns, analysis)
        or _check_cong_geju(analysis)
        or _check_zhengge(columns)
        or _check_soft_special_geju(columns, analysis)
        or GejuAnalysis(
            Geju.REGULAR,
            f"月支{columns.month.zhi}的藏干均未透出于年、月、时干，未取正格",
            "特殊格、专旺格、化气格、从格、两神成象和半壁江山均未命中，取普通格局",
        )
    )


def _score(value: Fraction) -> str:
    """权重相乘最多四位小数，依据保留判定时的实际分值。"""
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _check_hard_special_geju(columns: PillarGroup, analysis: ChartAnalysis) -> GejuAnalysis | None:
    day, hour = columns.day, columns.hour
    strength = analysis.strength
    level = strength.day_master_strength
    strong = level in (Strength.STRONG, Strength.VERY_STRONG)
    if day.gan == Tiangan.Ren and day.zhi == Dizhi.Chen and strong:
        count = sum(p.zhi == Dizhi.Chen for p in columns)
        if count >= 2:
            return GejuAnalysis(Geju.QI_QIANG_BEI, f"壬辰日，四支中有{count}个辰", f"日主旺衰为{level}")
    if (day.gan, day.zhi) in {
        (Tiangan.Ren, Dizhi.Chen),
        (Tiangan.Geng, Dizhi.Chen),
        (Tiangan.Geng, Dizhi.Xu),
        (Tiangan.Wu, Dizhi.Xu),
    }:
        return GejuAnalysis(Geju.KUIGANG, f"日柱{day.ganzhi}属于壬辰、庚辰、庚戌、戊戌四个魁罡日之一")

    # 日禄归时。临官位始终按日干取，不随星运显示口径改变。
    if (
        strong
        and day.gan.get_twelve_zhangsheng(hour.zhi) == TwelveZhangsheng.LinGuan
        and strength.month_ling_shishen_family != "官杀"
        and not any(
            p.ten_god in (Shishen.ZhengGuan, Shishen.QiSha, Shishen.ZhengCai, Shishen.PianCai)
            for p in (columns.year, columns.month, hour)
        )
        and strength.support_score >= strength.opposition_score
    ):
        return GejuAnalysis(
            Geju.GUI_LU,
            f"按十干禄位取法，时支{hour.zhi}为日干{day.gan}的临官位",
            f"月令属{strength.month_ling_shishen_family}，年、月、时干均未透财星或官杀",
            f"日主旺衰为{level}，扶助分{_score(strength.support_score)}不低于克泄耗分{_score(strength.opposition_score)}",
        )

    # 《三命通会》卷六“全逢润下”，三庚透干，申子辰全，不见明火。
    if day.gan == Tiangan.Geng and day.zhi in _JING_LAN_BRANCHES:
        stems = [p.gan for p in columns]
        branches = {p.zhi for p in columns}
        count = stems.count(Tiangan.Geng)
        if (
            count >= 3
            and _JING_LAN_BRANCHES.issubset(branches)
            and not any(stem.wuxing == Wuxing.Fire for stem in stems)
            and branches.isdisjoint((Dizhi.Si, Dizhi.Wu))
        ):
            return GejuAnalysis(
                Geju.JING_LAN_CHA,
                f"{day.ganzhi}日，四干有{count}个庚，四支见申、子、辰",
                "天干不见丙丁，地支不见巳午",
            )

    candidate = _DAY_HOUR_PATTERNS.get((day.gan, hour.zhi))
    if candidate is not None:
        return GejuAnalysis(candidate, f"日干为{day.gan}，时支为{hour.zhi}，仅按日干和时支筛选（时柱{hour.ganzhi}）")

    # 《三命通会》卷六所列日柱，身旺且财或官得时。
    if day.ganzhi in _GOU_CHEN_DAYS and strong and strength.month_ling_shishen_family in ("财星", "官杀"):
        return GejuAnalysis(
            Geju.GOU_CHEN_DE_WEI,
            f"日柱{day.ganzhi}在勾陈得位所取的七个日柱中",
            f"日主旺衰为{level}，月支{columns.month.zhi}属{strength.month_ling_shishen_family}",
        )
    if day.gan == Tiangan.Ren and day.zhi in (Dizhi.Yin, Dizhi.Wu) and strong:
        return GejuAnalysis(Geju.XUAN_WU_DANG_QUAN, f"日柱为{day.ganzhi}，取壬寅或壬午", f"日主旺衰为{level}")
    return None


def _check_soft_special_geju(columns: PillarGroup, analysis: ChartAnalysis) -> GejuAnalysis | None:
    scores = analysis.wuxing.items
    first, second, third = sorted(scores, key=lambda key: scores[key].score, reverse=True)[:3]
    total = analysis.wuxing.total_score
    a, b, c = (scores[key].score for key in (first, second, third))
    if total > 0 and b * 100 >= 28 * total and (a - b) * 100 <= 8 * total and c * 100 <= 14 * total:
        return GejuAnalysis(
            Geju.LIANG_SHEN_CHENG_XIANG,
            f"五行得分前两位为{first}（{a / total:.2%}）和{second}（{b / total:.2%}），占比均不低于28%",
            f"两者相差{(a - b) * 100 / total:.2f}个百分点，不超过8个百分点",
            f"其余五行最高占比为{c / total:.2%}，不超过14%",
        )

    repeated = [f"{p}出现{count}次" for p, count in Counter(p.ganzhi for p in columns).items() if count >= 2]
    if repeated:
        return GejuAnalysis(Geju.BAN_BI_JIANG_SHAN, "四柱中有相同干支，" + "、".join(repeated))
    return None


def _check_zhuanwang_geju(analysis: ChartAnalysis) -> GejuAnalysis | None:
    strength, elements = analysis.strength, analysis.wuxing
    strongest = elements.strongest
    if (
        strength.day_master_strength != Strength.VERY_STRONG
        or strongest is None
        or strongest != strength.day_master_wuxing
        or elements.total_score <= 0
        or strength.month_ling_shishen_family not in ("比劫", "印星")
    ):
        return None

    # 土与金沿用各自的扶助比例门槛。
    required = {Wuxing.Earth: 78, Wuxing.Metal: 70}.get(strongest, 72)
    share = elements.items[strongest].score / elements.total_score
    if (
        share * 100 < 45
        or strength.support_ratio * 100 < required
        or strength.day_master_root_score < _ZHUANWANG_MIN_ROOT
    ):
        return None
    mapping = {
        Wuxing.Wood: Geju.QU_ZHI,
        Wuxing.Fire: Geju.YAN_SHANG,
        Wuxing.Earth: Geju.JIA_SE,
        Wuxing.Water: Geju.RUN_XIA,
        Wuxing.Metal: Geju.CONG_GE,
    }
    leaders = [str(key) for key, item in elements.items.items() if item.score == elements.items[strongest].score]
    lead = f"{strongest}在五行中得分最高"
    if len(leaders) > 1:
        lead = f"{'、'.join(leaders)}并列最高，按木火土金水顺序取{strongest}"
    return GejuAnalysis(
        mapping[strongest],
        f"按本库专旺评分规则，日主{strongest}极强，月令属{strength.month_ling_shishen_family}",
        f"{lead}，占比{share:.2%}，不低于45%",
        f"扶助占比{strength.support_ratio:.2%}，不低于{required}%，通根分{_score(strength.day_master_root_score)}不低于1.2",
    )


def _check_huaqigeju(columns: PillarGroup, analysis: ChartAnalysis) -> GejuAnalysis | None:
    strength, elements = analysis.strength, analysis.wuxing
    if strength.day_master_strength in (Strength.STRONG, Strength.VERY_STRONG) or elements.total_score <= 0:
        return None
    # 先看月干，后看时干。只判断第一个与日干相合的邻干。
    day = columns.day.gan
    for position, other in (("月", columns.month.gan), ("时", columns.hour.gan)):
        if (day, other) in HUA_RULES:
            target, candidate, _ = HUA_RULES[day, other]
        elif (other, day) in HUA_RULES:
            target, _, candidate = HUA_RULES[other, day]
        else:
            continue

        share = elements.items[target].score / elements.total_score
        month_element = columns.month.zhi.wuxing
        if (
            share * 100 < 33
            or month_element not in (target, target.next(-1))
            or strength.day_master_root_score > _HUA_MAX_ROOT
        ):
            return None
        relation = "与化神同类" if month_element == target else f"生化神{target}"
        return GejuAnalysis(
            candidate,
            f"日干{day}与{position}干{other}五合，所取化神为{target}",
            f"月支{columns.month.zhi}属{month_element}，{relation}",
            f"{target}的得分占比{share:.2%}，不低于33%",
            f"日主旺衰为{strength.day_master_strength}，通根分{_score(strength.day_master_root_score)}不超过0.9",
        )
    return None


def _check_cong_geju(analysis: ChartAnalysis) -> GejuAnalysis | None:
    strength = analysis.strength
    scores = analysis.ten_god.family_scores
    total = sum(scores.values(), Fraction(0))
    if total <= 0:
        return None
    support = (scores["比劫"] + scores["印星"]) / total
    if (
        strength.day_master_strength == Strength.VERY_STRONG
        and support * 100 >= 80
        and strength.day_master_root_count >= 2
    ):
        return GejuAnalysis(
            Geju.CONG_QIANG,
            f"日主极强，通根{strength.day_master_root_count}处，达到两处的门槛",
            f"比劫与印星合计占十神得分的{support:.2%}，不低于80%",
        )
    if (
        strength.day_master_strength not in (Strength.VERY_WEAK, Strength.WEAK)
        or strength.support_ratio * 100 > 35
        or strength.day_master_root_score > _CONG_MAX_ROOT
        or strength.day_master_root_count > 0
    ):
        return None
    dominant, second = sorted(scores, key=scores.__getitem__, reverse=True)[:2]
    share = scores[dominant] / total
    gap = (scores[dominant] - scores[second]) / total
    if share * 100 < 42 or gap * 100 < 8:
        return None
    mapping = {
        "官杀": Geju.CONG_SHA,
        "财星": Geju.CONG_CAI,
        "食伤": Geju.CONG_ER,
        "印星": Geju.CONG_YIN,
        "比劫": Geju.CONG_QIANG,
    }
    return GejuAnalysis(
        mapping[dominant],
        f"日主旺衰为{strength.day_master_strength}，无根，扶助占比{strength.support_ratio:.2%}，不超过35%",
        f"{dominant}占十神得分的{share:.2%}，不低于42%",
        f"比次位{second}高{gap * 100:.2f}个百分点，达到8个百分点的门槛",
    )


def _check_zhengge(columns: PillarGroup) -> GejuAnalysis | None:
    # 地支藏干已有本气、中气、余气的顺序。取第一个透干者，并列出全部透出位置。
    exposed = (("年", columns.year.gan), ("月", columns.month.gan), ("时", columns.hour.gan))
    for hidden in columns.month.hidden_stems:
        positions = [f"{position}干" for position, stem in exposed if stem == hidden.stem]
        if positions:
            return GejuAnalysis(
                ZHENGGE_MAP[hidden.ten_god],
                f"月支{columns.month.zhi}的{hidden.role}{hidden.stem}透于{'、'.join(positions)}",
                f"日干{columns.day.gan}以{hidden.stem}为{hidden.ten_god}，按月令藏干透出取格",
            )
    return None
