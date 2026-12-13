"""按参照柱独立复核各组神煞。表的来源与有分歧的取法见 docs/bazi_chart_api.md。"""

import unittest
from datetime import datetime
from itertools import combinations

from divicast.birth_chart import BirthChart, BirthChartRules, Gender, PillarPosition, SanqiMethod, TianyiMethod
from divicast.entities.daemon import Daemon
from tests.test_birth_reference_tables import BRANCHES, CYCLE, STEMS

COLUMNS = (PillarPosition.YEAR, PillarPosition.MONTH, PillarPosition.DAY, PillarPosition.HOUR)
YEAR, MONTH, DAY, HOUR = COLUMNS
LU = "寅卯巳午巳午申酉亥子"
TRIADS = ("申子辰", "亥卯未", "寅午戌", "巳酉丑")
# 按 docs/bazi_output_coverage.md 的六旬顺序，两柱共用一个纳音。
NAYIN = [
    "海中金",
    "炉中火",
    "大林木",
    "路旁土",
    "剑锋金",
    "山头火",
    "涧下水",
    "城墙土",
    "白蜡金",
    "杨柳木",
    "泉中水",
    "屋上土",
    "霹雳火",
    "松柏木",
    "长流水",
    "沙中金",
    "山下火",
    "平地木",
    "壁上土",
    "金箔金",
    "佛灯火",
    "天河水",
    "大驿土",
    "钗钐金",
    "桑柘木",
    "大溪水",
    "沙中土",
    "天上火",
    "石榴木",
    "大海水",
]

# 规则覆盖的单位是 (名称, 参照柱组合, 落柱)。同名的年、日来源需要各自出现。
# 词馆按日干查整柱时，没有日干与被查干支同干的情况。
SOURCE_TARGETS = (
    ("年 日", "年月日时", "天乙贵人 太极贵人 国印 文昌贵人 金舆 福星贵人 天厨贵人 天官贵人"),
    ("月", "年月日时", "天德贵人 月德贵人 天德合 月德合 血刃 德秀贵人"),
    ("日", "年月日时", "禄神 羊刃 飞刃 流霞 红艳"),
    ("年", "月日时", "学堂 词馆 灾煞 孤辰 寡宿 红鸾 天喜 勾绞煞 元辰 丧门 吊客 披麻 披头 六厄"),
    ("日", "月日时", "学堂"),
    ("日", "月时", "词馆"),
    ("月", "年日时", "天医星"),
    ("年", "月日时", "将星 驿马 华盖 亡神 劫煞 空亡 桃花 天罗地网"),
    ("日", "年月时", "将星 驿马 华盖 亡神 劫煞 空亡 桃花 天罗地网"),
    ("月", "日", "天赦星 四废 天转 地转"),
    ("日", "日", "阴差阳错 魁罡 孤鸾 十恶大败 金神 十灵 六秀 八专 九丑 进神"),
    ("时", "时", "金神"),
    ("年 月", "日时", "童子煞"),
    ("日时", "日", "拱禄"),
    ("日", "时", "隔角煞"),
    *((group, group, "三奇贵人") for group in ("年月日", "年月时", "年日时", "月日时")),
)


def _source_targets():
    positions = dict(zip("年月日时", COLUMNS, strict=True))
    return {
        (name, tuple(positions[ref] for ref in source), positions[target])
        for sources, targets, names in SOURCE_TARGETS
        for name in names.split()
        for source in sources.split()
        for target in targets
    }


def birth_samples():
    for i in range(720):
        yield datetime(1984 + i // 12, 1 + i % 12, 1 + (i * 11) % 28, (i // 5) % 24), Gender(i % 2)
    # 补上庚年干查时支的天官、国印、金舆、文昌、天厨，原样本只命中过其他来源。
    for hour in (2, 8, 20, 22):
        yield datetime(1990, 8, 15, hour), Gender.Male


def _step(branch, count):
    return BRANCHES[(BRANCHES.index(branch) + count) % 12]


def _expected(pillars, gender, rules):
    """按独立对照表推导每条命中。参照柱、依据、落柱和命中字都参与比较。"""
    year, month, day, hour = pillars
    year_branch, month_branch = year[1], month[1]
    day_index = STEMS.index(day[0])
    month_index = (BRANCHES.index(month_branch) - 2) % 12
    season = month_index // 3
    month_group = next(k for k, v in enumerate(TRIADS) if month_branch in v)
    sound = "金木水火土".index(_sound_element(year))
    sound_basis = f"年柱纳音{NAYIN[CYCLE.index(year) // 2]}"
    month_basis = f"月支{month_branch}"
    day_basis = f"日干{day[0]}"
    geng = "寅午" if rules.tianyi == TianyiMethod.GENG_YIN_WU else "丑未"
    tianyi = ("丑未", "子申", "亥酉", "亥酉", "丑未", "子申", geng, "寅午", "卯巳", "卯巳")
    result = []

    for i, pillar in enumerate(pillars):
        s, b = pillar

        def check(sources, basis, matched, conditions, target=COLUMNS[i]):
            for name, applies in conditions.items():
                if applies:
                    result.append((name, sources, target, basis, matched))

        for j, title in ((0, "年"), (2, "日")):
            base = pillars[j]
            k = STEMS.index(base[0])
            source = (COLUMNS[j],)
            check(
                source,
                f"{title}干{base[0]}",
                b,
                {
                    "天乙贵人": b in tianyi[k],
                    "太极贵人": b in ["子午", "卯酉", "丑辰未戌", "寅亥", "巳申"][k // 2],
                    "天厨贵人": b == LU[(k + 2) % 10],
                    "金舆": b == _step(LU[k], 2),
                    "国印": b == _step(LU[k], 8),
                    "文昌贵人": b == "巳午申酉申酉亥子寅卯"[k],
                    "福星贵人": b in ["子寅", "丑卯", "子寅", "亥", "申", "未", "午", "巳", "辰", "丑卯"][k],
                    "天官贵人": b == "未辰巳酉戌卯丑申寅午"[k],
                },
            )
            if i == j:
                continue
            triad = next(v for v in TRIADS if base[1] in v)
            check(
                source,
                f"{title}支{base[1]}",
                b,
                {
                    "将星": b == triad[1],
                    "华盖": b == triad[2],
                    "驿马": b == _step(triad[0], 6),
                    "亡神": b == _step(triad[0], 3),
                    "劫煞": b == _step(triad[0], 9),
                    "桃花": b == _step(triad[0], 1),
                    "天罗地网": {b, base[1]} in (set("辰巳"), set("戌亥")),
                },
            )
            first = _step(base[1], -k)
            void = _step(first, -2) + _step(first, -1)
            check(source, f"{title}柱甲{first}旬空{void}", b, {"空亡": b in void})

        blade = _step(LU[day_index], 1 if day_index % 2 == 0 else -1)
        check(
            (DAY,),
            day_basis,
            b,
            {
                "禄神": b == LU[day_index],
                "羊刃": b == blade,
                "飞刃": b == _step(blade, 6),
                "流霞": b == "酉戌未申巳午辰卯亥寅"[day_index],
                "红艳": b == "午午寅未辰辰戌酉子申"[day_index],
            },
        )
        for name, table in (("天德贵人", "丁申壬辛亥甲癸寅丙乙巳庚"), ("天德合", "壬巳丁丙寅己戊亥辛庚申乙")):
            symbol = table[month_index]
            check((MONTH,), month_basis, symbol, {name: symbol in pillar})
        check(
            (MONTH,),
            month_basis,
            b,
            {
                "天医星": b == _step(month_branch, -1),
                "血刃": b == "丑未寅申卯酉辰戌巳亥午子"[month_index],
            },
        )
        check(
            (MONTH,),
            month_basis,
            s,
            {
                "月德贵人": s == "壬甲丙庚"[month_group],
                "月德合": s == "丁己辛乙"[month_group],
                "德秀贵人": s in ("壬癸戊己丙辛甲", "甲乙丁壬", "丙丁戊癸", "庚辛乙")[month_group],
            },
        )

        if i:
            # 年柱纳音查地支、日干查整柱，两种查法可以同时命中。
            check((YEAR,), sound_basis, b, {"学堂": b == "巳亥申寅申"[sound], "词馆": b == "申寅亥巳亥"[sound]})
            check(
                (DAY,),
                day_basis,
                pillar,
                {
                    "学堂": pillar
                    == ["己亥", "壬午", "丙寅", "丁酉", "戊寅", "己酉", "辛巳", "甲子", "甲申", "乙卯"][day_index],
                    "词馆": pillar
                    == ["庚寅", "辛卯", "乙巳", "戊午", "丁巳", "庚午", "壬申", "癸酉", "癸亥", "壬戌"][day_index],
                },
            )
            y = BRANCHES.index(year_branch)
            captain = next(v[1] for v in TRIADS if year_branch in v)
            check(
                (YEAR,),
                f"年支{year_branch}",
                b,
                {
                    "灾煞": b == _step(captain, 6),
                    "六厄": b == _step(captain, 3),
                    "孤辰": b == _step(year_branch, 3 - (y + 1) % 3),
                    "寡宿": b == _step(year_branch, -1 - (y + 1) % 3),
                    "红鸾": b == _step("卯", -y),
                    "天喜": b == _step("酉", -y),
                    "披头": b == _step("辰", -y),
                    "丧门": b == _step(year_branch, 2),
                    "吊客": b == _step(year_branch, -2),
                    "勾绞煞": b == _step(year_branch, 3),
                    "披麻": b == _step(year_branch, -3),
                },
            )
            delta = 7 if (y % 2 == 0) == (gender == Gender.Male) else 5
            check((YEAR,), f"年柱{year}、{gender}命", b, {"元辰": b == _step(year_branch, delta)})
        if i in (2, 3):
            label = "日" if i == 2 else "时"
            check((COLUMNS[i],), f"{label}柱{pillar}", pillar, {"金神": pillar in ("乙丑", "己巳", "癸酉")})
            check((MONTH,), month_basis, b, {"童子煞": b in ("寅子" if season % 2 == 0 else "卯未辰")})
            check((YEAR,), sound_basis, b, {"童子煞": b in ("午卯", "午卯", "酉戌", "酉戌", "辰巳")[sound]})
        if i == 2:
            by_sound = (sound == 3 and b in "戌亥") or (sound in (2, 4) and b in "辰巳")
            check((YEAR,), sound_basis, b, {"天罗地网": by_sound})
            check(
                (MONTH,),
                month_basis,
                day,
                {
                    "天赦星": day == ("戊寅", "甲午", "戊申", "甲子")[season],
                    "四废": day in ("庚申 辛酉", "壬子 癸亥", "甲寅 乙卯", "丙午 丁巳")[season].split(),
                    "天转": day == ("乙卯", "丙午", "辛酉", "壬子")[season],
                    "地转": day == ("辛卯", "戊午", "癸酉", "丙子")[season],
                },
            )
            check(
                (DAY,),
                f"日柱{day}",
                day,
                {
                    "十恶大败": LU[day_index] in (_step(b, -day_index - 1), _step(b, -day_index - 2)),
                    "进神": day in ("甲子", "甲午", "己卯", "己酉"),
                    "十灵": day in ["甲辰", "乙亥", "丙辰", "丁酉", "戊午", "庚寅", "庚戌", "辛亥", "壬寅", "癸未"],
                    "六秀": day in ["丙午", "丁未", "戊子", "戊午", "己丑", "己未"],
                    "魁罡": day in ["庚辰", "庚戌", "壬辰", "戊戌"],
                    "八专": day in ["甲寅", "乙卯", "丁未", "戊戌", "己未", "庚申", "辛酉", "癸丑"],
                    "九丑": day in ["丁酉", "戊子", "戊午", "己卯", "己酉", "辛卯", "辛酉", "壬子", "壬午"],
                    "阴差阳错": day
                    in ["丙子", "丙午", "丁丑", "丁未", "戊寅", "戊申", "辛卯", "辛酉", "壬辰", "壬戌", "癸巳", "癸亥"],
                    "孤鸾": day in ["甲寅", "乙巳", "丙午", "丁巳", "戊午", "戊申", "辛亥", "壬子"],
                },
            )
            gonglu = day + hour in ("癸亥癸丑", "癸丑癸亥", "丁巳丁未", "己未己巳", "戊辰戊午")
            check((DAY, HOUR), f"日柱{day}、时柱{hour}", day, {"拱禄": gonglu})
        if i == 3:
            check((DAY,), f"日支{day[1]}", b, {"隔角煞": b == _step(day[1], 2)})

    sequences = {"甲戊庚", "乙丙丁", "壬癸辛"}
    groups = combinations(range(4), 3)
    if rules.sanqi == SanqiMethod.CONSECUTIVE_FORWARD:
        groups = ((0, 1, 2), (1, 2, 3))
    else:
        sequences |= {seq[::-1] for seq in sequences}
    for combo in groups:
        seq = "".join(pillars[i][0] for i in combo)
        if seq in sequences:
            sources = tuple(COLUMNS[i] for i in combo)
            for i in combo:
                result.append(("三奇贵人", sources, COLUMNS[i], seq, pillars[i][0]))
    return result


def _sound_element(pillar):
    # 纳音简算：干两两分组取 1..5，支每六位一轮两两取 1..3。
    value = STEMS.index(pillar[0]) // 2 + BRANCHES.index(pillar[1]) % 6 // 2 + 2
    return "木金水火土"[(value - 1) % 5]


class TestShenshaAudit(unittest.TestCase):
    def check_hits(self, chart, rules):
        expected = _expected(tuple(map(str, chart.pillars)), chart.gender, rules)
        actual = [(str(h.star), h.sources, h.target, h.basis, h.matched) for h in chart.natal.shensha]
        # 同星同柱按来源分别保留，漏报、重复和错配都应失败。旧接口才按名称去重。
        self.assertCountEqual(actual, expected)
        columns = (chart.yearzhu, chart.monthzhu, chart.dayzhu, chart.bihourzhu)
        for pos, column in zip(COLUMNS, columns, strict=True):
            names = {name for name, _, target, _, _ in expected if target == pos}
            self.assertCountEqual([str(v) for v in column.shensha], names, pos)

    def test_all_names_and_positions_on_real_birth_times(self):
        seen = set()
        sources = set()
        defaults = BirthChartRules()
        for instant, gender in birth_samples():
            chart = BirthChart.from_normalized_time(instant, gender)
            with self.subTest(instant=instant):
                self.check_hits(chart, defaults)
                for hit in chart.natal.shensha:
                    seen.add(hit.star)
                    sources.add((str(hit.star), hit.sources, hit.target))
        self.assertSetEqual(sources, _source_targets())
        self.assertEqual(
            seen, set(Daemon) - {Daemon.Wenchang, Daemon.Tianyi, Daemon.Yangren, Daemon.Mouxing, Daemon.GuchenGuasu}
        )

    def test_alternative_tianyi_and_sanqi_sources(self):
        rules = BirthChartRules(tianyi=TianyiMethod.GENG_YIN_WU, sanqi=SanqiMethod.CONSECUTIVE_FORWARD)
        for instant, gender in birth_samples():
            with self.subTest(instant=instant):
                self.check_hits(BirthChart.from_normalized_time(instant, gender, rules=rules), rules)

    def test_consecutive_sanqi(self):
        for dt, count in ((datetime(1985, 10, 15, 12), 3), (datetime(2024, 4, 11, 8), 0)):
            chart = BirthChart.from_normalized_time(
                dt,
                Gender.Male,
                rules=BirthChartRules(sanqi=SanqiMethod.CONSECUTIVE_FORWARD),
            )
            self.assertEqual(sum(hit.star == Daemon.Sanqiguiren for hit in chart.natal.shensha), count)
