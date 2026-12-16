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
from typing import TYPE_CHECKING

from ..entities.ganzhi import Dizhi, Shishen, SixtyJiazi, Tiangan, TwelveZhangsheng
from ..entities.wuxing import Wuxing
from .analysis_enums import Geju, Strength
from .analysis_models import ChartAnalysis, GejuAnalysis

if TYPE_CHECKING:
    from .details import HiddenStem, PillarGroup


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


def analyze_geju(columns: PillarGroup, analysis: ChartAnalysis) -> GejuAnalysis:
    """格局分析主题: 读取命盘与分析上下文并返回格局结果。"""
    result = GejuAnalysis()

    geju = _check_hard_special_geju(columns, analysis)
    if geju:
        result.geju = geju
        return result

    geju = _check_zhuanwang_geju(columns, analysis)
    if geju:
        result.geju = geju
        return result

    geju = _check_huaqigeju(columns, analysis)
    if geju:
        result.geju = geju
        return result

    geju = _check_cong_geju(columns, analysis)
    if geju:
        result.geju = geju
        return result

    geju = _check_zhengge(columns)
    if geju:
        result.geju = geju
        return result

    geju = _check_soft_special_geju(columns, analysis)
    if geju:
        result.geju = geju
        return result

    result.geju = Geju.REGULAR
    return result


def _check_hard_special_geju(columns: PillarGroup, analysis: ChartAnalysis) -> Geju | None:
    if _is_qiqiang_bei(columns, analysis):
        return Geju.QI_QIANG_BEI
    if _is_kuigang(columns):
        return Geju.KUIGANG
    if _is_guilu(columns, analysis):
        return Geju.GUI_LU
    if _is_jinglan_cha(columns):
        return Geju.JING_LAN_CHA
    if _is_liu_jia_qu_gan(columns):
        return Geju.LIU_JIA_QU_GAN
    if _is_liu_yi_shu_gui(columns):
        return Geju.LIU_YI_SHU_GUI
    if _is_liu_yin_chao_yang(columns):
        return Geju.LIU_YIN_CHAO_YANG
    if _is_liu_ren_qu_gen(columns):
        return Geju.LIU_REN_QU_GEN
    if _is_gou_chen_de_wei(columns, analysis):
        return Geju.GOU_CHEN_DE_WEI
    if _is_xuan_wu_dang_quan(columns, analysis):
        return Geju.XUAN_WU_DANG_QUAN
    return None


def _check_soft_special_geju(columns: PillarGroup, analysis: ChartAnalysis) -> Geju | None:
    if _is_liang_shen_cheng_xiang(analysis):
        return Geju.LIANG_SHEN_CHENG_XIANG
    if _is_ban_bi_jiang_shan(columns):
        return Geju.BAN_BI_JIANG_SHAN
    return None


def _is_kuigang(columns: PillarGroup) -> bool:
    return (columns.day.gan, columns.day.zhi) in {
        (Tiangan.Ren, Dizhi.Chen),
        (Tiangan.Geng, Dizhi.Chen),
        (Tiangan.Geng, Dizhi.Xu),
        (Tiangan.Wu, Dizhi.Xu),
    }


def _is_guilu(columns: PillarGroup, analysis: ChartAnalysis) -> bool:
    # 日禄归时：时支为日干的临官位。月令为官杀或天干透财官时先按财官论。
    if columns.day.gan.get_twelve_zhangsheng(columns.hour.zhi) != TwelveZhangsheng.LinGuan:
        return False
    if analysis.strength.month_ling_shishen_family == "官杀":
        return False
    if any(
        zhu.ten_god in (Shishen.ZhengGuan, Shishen.QiSha, Shishen.ZhengCai, Shishen.PianCai)
        for zhu in (columns.year, columns.month, columns.hour)
    ):
        return False

    strength = analysis.strength.day_master_strength
    support = analysis.strength.support_score
    oppose = analysis.strength.opposition_score
    return strength in (Strength.STRONG, Strength.VERY_STRONG) and support >= oppose


def _is_qiqiang_bei(columns: PillarGroup, analysis: ChartAnalysis) -> bool:
    if columns.day.gan != Tiangan.Ren or columns.day.zhi != Dizhi.Chen:
        return False
    chen_count = sum(
        1 for zhi in [columns.year.zhi, columns.month.zhi, columns.day.zhi, columns.hour.zhi] if zhi == Dizhi.Chen
    )
    strength = analysis.strength.day_master_strength
    return chen_count >= 2 and strength in (Strength.STRONG, Strength.VERY_STRONG)


def _is_jinglan_cha(columns: PillarGroup) -> bool:
    if columns.day.gan != Tiangan.Geng or columns.day.zhi not in _JING_LAN_BRANCHES:
        return False
    # 取《三命通会》卷六“全逢润下”的条件，三庚透干，申子辰全，不见明火。
    stems = [pillar.gan for pillar in columns]
    branches = {pillar.zhi for pillar in columns}
    return (
        stems.count(Tiangan.Geng) >= 3
        and _JING_LAN_BRANCHES.issubset(branches)
        and not any(stem.wuxing == Wuxing.Fire for stem in stems)
        and branches.isdisjoint((Dizhi.Si, Dizhi.Wu))
    )


def _is_liu_jia_qu_gan(columns: PillarGroup) -> bool:
    return columns.day.gan == Tiangan.Jia and columns.hour.zhi == Dizhi.Hai


def _is_liu_yi_shu_gui(columns: PillarGroup) -> bool:
    return columns.day.gan == Tiangan.Yi and columns.hour.zhi == Dizhi.Zi


def _is_liu_yin_chao_yang(columns: PillarGroup) -> bool:
    return columns.day.gan == Tiangan.Xin and columns.hour.zhi == Dizhi.Chou


def _is_liu_ren_qu_gen(columns: PillarGroup) -> bool:
    # 壬日按五鼠遁从庚子起，寅时必为壬寅。
    return columns.day.gan == Tiangan.Ren and columns.hour.zhi == Dizhi.Yin


def _is_gou_chen_de_wei(columns: PillarGroup, analysis: ChartAnalysis) -> bool:
    # 《三命通会》卷六所列日柱，身旺且财或官得时。
    return (
        columns.day.ganzhi in _GOU_CHEN_DAYS
        and analysis.strength.day_master_strength in (Strength.STRONG, Strength.VERY_STRONG)
        and analysis.strength.month_ling_shishen_family in ("财星", "官杀")
    )


def _is_xuan_wu_dang_quan(columns: PillarGroup, analysis: ChartAnalysis) -> bool:
    if columns.day.gan != Tiangan.Ren or columns.day.zhi not in (Dizhi.Yin, Dizhi.Wu):
        return False
    strength = analysis.strength.day_master_strength
    return strength in (Strength.STRONG, Strength.VERY_STRONG)


def _is_liang_shen_cheng_xiang(analysis: ChartAnalysis) -> bool:
    scores = _element_scores(analysis)
    total = sum(scores.values())
    if total <= 0:
        return False

    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    (_, first_score), (_, second_score) = ordered[:2]
    remaining = ordered[2:]

    first_ratio = first_score / total
    second_ratio = second_score / total
    return (
        first_ratio >= 0.28
        and second_ratio >= 0.28
        and abs(first_ratio - second_ratio) <= 0.08
        and all(score / total <= 0.14 for _, score in remaining)
    )


def _is_ban_bi_jiang_shan(columns: PillarGroup) -> bool:
    pillars = [pillar.ganzhi for pillar in columns]
    return any(count >= 2 for count in Counter(pillars).values())


def _check_zhuanwang_geju(columns: PillarGroup, analysis: ChartAnalysis) -> Geju | None:
    strength = analysis.strength.day_master_strength
    if strength != Strength.VERY_STRONG:
        return None

    scores = _element_scores(analysis)
    total = sum(scores.values())
    if total <= 0:
        return None

    strongest = analysis.wuxing.strongest
    day_master_wuxing = analysis.strength.day_master_wuxing
    support_ratio = analysis.strength.support_ratio
    root_score = analysis.strength.day_master_root_score
    month_family = analysis.strength.month_ling_shishen_family
    strongest_ratio = scores.get(strongest, 0.0) / total if strongest else 0.0

    if strongest is None or strongest != day_master_wuxing:
        return None
    if strongest_ratio < 0.45:
        return None
    required_support_ratio = 0.72
    if strongest == Wuxing.Earth:
        # 土旺盘在四库支与火印并见时容易被高估，适当收紧稼穑格门槛。
        required_support_ratio = 0.78
    elif strongest == Wuxing.Metal:
        # 从革格常见金旺而带少量水泄，支持比率略低于其他专旺盘。
        required_support_ratio = 0.70

    if support_ratio < required_support_ratio or root_score < 1.2:
        return None
    if month_family not in ("比劫", "印星"):
        return None

    mapping = {
        Wuxing.Wood: Geju.QU_ZHI,
        Wuxing.Fire: Geju.YAN_SHANG,
        Wuxing.Earth: Geju.JIA_SE,
        Wuxing.Water: Geju.RUN_XIA,
        Wuxing.Metal: Geju.CONG_GE,
    }
    return mapping.get(strongest)


def _check_huaqigeju(columns: PillarGroup, analysis: ChartAnalysis) -> Geju | None:
    strength = analysis.strength.day_master_strength
    if strength in (Strength.STRONG, Strength.VERY_STRONG):
        return None

    pair = _find_day_adjacent_hua_pair(columns)
    if pair is None:
        return None

    left, right = pair
    rule_key = None
    rule = None
    for candidate_key, candidate_rule in HUA_RULES.items():
        if {left, right} == {candidate_key[0], candidate_key[1]}:
            rule_key = candidate_key
            rule = candidate_rule
            break
    if rule is None or rule_key is None:
        return None

    target_element, left_geju, right_geju = rule
    scores = _element_scores(analysis)
    total = sum(scores.values())
    if total <= 0:
        return None

    target_ratio = scores[target_element] / total
    month_element = columns.month.zhi.wuxing
    root_score = analysis.strength.day_master_root_score

    if target_ratio < 0.33:
        return None
    if month_element not in (target_element, _generator_of(target_element)):
        return None
    if root_score > 0.9:
        return None

    return left_geju if columns.day.gan == rule_key[0] else right_geju


def _check_cong_geju(columns: PillarGroup, analysis: ChartAnalysis) -> Geju | None:
    strength = analysis.strength.day_master_strength
    family_scores = analysis.ten_god.family_scores
    total_family = sum(family_scores.values())
    if total_family <= 0:
        return None

    support_ratio = analysis.strength.support_ratio
    root_score = analysis.strength.day_master_root_score
    root_count = analysis.strength.day_master_root_count

    support_family_ratio = (family_scores.get("比劫", 0.0) + family_scores.get("印星", 0.0)) / total_family
    if strength == Strength.VERY_STRONG and support_family_ratio >= 0.8 and root_count >= 2:
        return Geju.CONG_QIANG

    if strength not in (Strength.VERY_WEAK, Strength.WEAK):
        return None
    if support_ratio > 0.35 or root_score > 0.45 or root_count > 0:
        return None

    dominant_family, dominant_score = max(family_scores.items(), key=lambda item: item[1])
    ordered = sorted(family_scores.values(), reverse=True)
    dominant_ratio = dominant_score / total_family
    second_ratio = ordered[1] / total_family if len(ordered) > 1 else 0.0

    if dominant_ratio < 0.42 or (dominant_ratio - second_ratio) < 0.08:
        return None

    mapping = {
        "官杀": Geju.CONG_SHA,
        "财星": Geju.CONG_CAI,
        "食伤": Geju.CONG_ER,
        "印星": Geju.CONG_YIN,
        "比劫": Geju.CONG_QIANG,
    }
    return mapping.get(dominant_family)


def _check_zhengge(columns: PillarGroup) -> Geju | None:
    month_canggan = columns.month.hidden_stems
    exposed_stems = {
        columns.year.gan,
        columns.month.gan,
        columns.hour.gan,
    }

    commander: HiddenStem | None = None
    for canggan in month_canggan:
        if canggan.stem in exposed_stems:
            commander = canggan
            break

    if commander is None:
        return None

    shishen = commander.ten_god
    return ZHENGGE_MAP.get(shishen)


def _find_day_adjacent_hua_pair(columns: PillarGroup) -> tuple[Tiangan, Tiangan] | None:
    candidates = [
        (columns.month.gan, columns.day.gan),
        (columns.day.gan, columns.hour.gan),
    ]
    for left, right in candidates:
        if (left, right) in HUA_RULES or (right, left) in HUA_RULES:
            return left, right
    return None


def _element_scores(analysis: ChartAnalysis) -> dict[Wuxing, float]:
    return {
        Wuxing.Wood: analysis.wuxing.items[Wuxing.Wood].score,
        Wuxing.Fire: analysis.wuxing.items[Wuxing.Fire].score,
        Wuxing.Earth: analysis.wuxing.items[Wuxing.Earth].score,
        Wuxing.Metal: analysis.wuxing.items[Wuxing.Metal].score,
        Wuxing.Water: analysis.wuxing.items[Wuxing.Water].score,
    }


def _generator_of(target: Wuxing) -> Wuxing:
    return target.next(-1)
