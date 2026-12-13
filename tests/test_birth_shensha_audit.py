"""按参照柱独立复核各组神煞。表的来源与有分歧的取法见 docs/bazi_chart_api.md。"""

import unittest
from datetime import datetime
from itertools import combinations

from divicast.birth_chart import BirthChart, BirthChartRules, Gender, PillarPosition, SanqiMethod
from divicast.entities.daemon import Daemon

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
COLUMNS = (PillarPosition.YEAR, PillarPosition.MONTH, PillarPosition.DAY, PillarPosition.HOUR)
LU = "寅卯巳午巳午申酉亥子"
TRIADS = ("申子辰", "亥卯未", "寅午戌", "巳酉丑")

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


def _expected(pillars, gender):
    """按十干顺序、地支位移、三合局、节季及特定干支分组，返回每柱应有的名称集合。"""
    year, month, day, hour = pillars
    year_branch, month_branch = year[1], month[1]
    day_index = STEMS.index(day[0])
    month_index = (BRANCHES.index(month_branch) - 2) % 12
    season = month_index // 3
    result = [set() for _ in pillars]
    for i, pillar in enumerate(pillars):
        s, b = pillar
        hits = result[i]

        def match(name, ok, hits=hits):
            if ok:
                hits.add(name)

        for j in (0, 2):
            base = pillars[j]
            k = STEMS.index(base[0])
            match("天乙贵人", b in ["丑未", "子申", "亥酉", "亥酉", "丑未", "子申", "丑未", "寅午", "卯巳", "卯巳"][k])
            match("太极贵人", b in ["子午", "卯酉", "丑辰未戌", "寅亥", "巳申"][k // 2])
            match("天厨贵人", b == LU[(k + 2) % 10])
            match("金舆", b == _step(LU[k], 2))
            match("国印", b == _step(LU[k], 8))
            match("文昌贵人", b == "巳午申酉申酉亥子寅卯"[k])
            match("福星贵人", b in ["子寅", "丑卯", "子寅", "亥", "申", "未", "午", "巳", "辰", "丑卯"][k])
            match("天官贵人", b == "未辰巳酉戌卯丑申寅午"[k])
            if i == j:
                continue
            triad = next(v for v in TRIADS if base[1] in v)
            match("将星", b == triad[1])
            match("华盖", b == triad[2])
            match("驿马", b == _step(triad[0], 6))
            match("亡神", b == _step(triad[0], 3))
            match("劫煞", b == _step(triad[0], 9))
            match("桃花", b == _step(triad[0], 1))
            match("天罗地网", {b, base[1]} in (set("辰巳"), set("戌亥")))
            first = _step(base[1], -k)
            match("空亡", b in (_step(first, -1), _step(first, -2)))

        blade = _step(LU[day_index], 1 if day_index % 2 == 0 else -1)
        match("禄神", b == LU[day_index])
        match("羊刃", b == blade)
        match("飞刃", b == _step(blade, 6))
        match("流霞", b == "酉戌未申巳午辰卯亥寅"[day_index])
        match("红艳", b == "午午寅未辰辰戌酉子申"[day_index])
        match("天德贵人", "丁申壬辛亥甲癸寅丙乙巳庚"[month_index] in pillar)
        match("天德合", "壬巳丁丙寅己戊亥辛庚申乙"[month_index] in pillar)
        match("天医星", b == _step(month_branch, -1))
        match("血刃", b == "丑未寅申卯酉辰戌巳亥午子"[month_index])
        group = next(k for k, v in enumerate(TRIADS) if month_branch in v)
        match("月德贵人", s == "壬甲丙庚"[group])
        match("月德合", s == "丁己辛乙"[group])
        match("德秀贵人", s in ("壬癸戊己丙辛甲", "甲乙丁壬", "丙丁戊癸", "庚辛乙")[group])

        # 金木水火土的纳音顺序与天干顺序独立。
        sound = "金木水火土".index(_sound_element(year))
        if i:
            match(
                "学堂",
                b == "巳亥申寅申"[sound]
                or pillar
                == ["己亥", "壬午", "丙寅", "丁酉", "戊寅", "己酉", "辛巳", "甲子", "甲申", "乙卯"][day_index],
            )
            match(
                "词馆",
                b == "申寅亥巳亥"[sound]
                or pillar
                == ["庚寅", "辛卯", "乙巳", "戊午", "丁巳", "庚午", "壬申", "癸酉", "癸亥", "壬戌"][day_index],
            )
            y = BRANCHES.index(year_branch)
            captain = next(v[1] for v in TRIADS if year_branch in v)
            match("灾煞", b == _step(captain, 6))
            match("六厄", b == _step(captain, 3))
            match("孤辰", b == _step(year_branch, 3 - (y + 1) % 3))
            match("寡宿", b == _step(year_branch, -1 - (y + 1) % 3))
            match("红鸾", b == _step("卯", -y))
            match("天喜", b == _step("酉", -y))
            match("披头", b == _step("辰", -y))
            match("元辰", b == _step(year_branch, 7 if (y % 2 == 0) == (gender == Gender.Male) else 5))
            for name, distance in (("丧门", 2), ("吊客", -2), ("勾绞煞", 3), ("披麻", -3)):
                match(name, b == _step(year_branch, distance))
        if i in (2, 3):
            match("金神", pillar in ("乙丑", "己巳", "癸酉"))
            match(
                "童子煞",
                b in ("寅子" if season % 2 == 0 else "卯未辰") or b in ("午卯", "午卯", "酉戌", "酉戌", "辰巳")[sound],
            )
        if i == 2:
            match("天罗地网", (sound == 3 and b in "戌亥") or (sound in (2, 4) and b in "辰巳"))
            match("天赦星", day == ("戊寅", "甲午", "戊申", "甲子")[season])
            match("四废", day in ("庚申 辛酉", "壬子 癸亥", "甲寅 乙卯", "丙午 丁巳")[season].split())
            match("天转", day == ("乙卯", "丙午", "辛酉", "壬子")[season])
            match("地转", day == ("辛卯", "戊午", "癸酉", "丙子")[season])
            match("十恶大败", LU[day_index] in (_step(b, -day_index - 1), _step(b, -day_index - 2)))
            match("进神", day in ("甲子", "甲午", "己卯", "己酉"))
            match("拱禄", day + hour in ("癸亥癸丑", "癸丑癸亥", "丁巳丁未", "己未己巳", "戊辰戊午"))
            for name, choices in (
                ("十灵", "甲辰 乙亥 丙辰 丁酉 戊午 庚寅 庚戌 辛亥 壬寅 癸未"),
                ("六秀", "丙午 丁未 戊子 戊午 己丑 己未"),
                ("魁罡", "庚辰 庚戌 壬辰 戊戌"),
                ("八专", "甲寅 乙卯 丁未 戊戌 己未 庚申 辛酉 癸丑"),
                ("九丑", "丁酉 戊子 戊午 己卯 己酉 辛卯 辛酉 壬子 壬午"),
                ("阴差阳错", "丙子 丙午 丁丑 丁未 戊寅 戊申 辛卯 辛酉 壬辰 壬戌 癸巳 癸亥"),
                ("孤鸾", "甲寅 乙巳 丙午 丁巳 戊午 戊申 辛亥 壬子"),
            ):
                match(name, day in choices.split())
        if i == 3:
            match("隔角煞", b == _step(day[1], 2))
    for combo in combinations(range(4), 3):
        seq = "".join(pillars[i][0] for i in combo)
        if seq in ("甲戊庚", "乙丙丁", "壬癸辛") or seq[::-1] in ("甲戊庚", "乙丙丁", "壬癸辛"):
            for i in combo:
                result[i].add("三奇贵人")
    return result


def _sound_element(pillar):
    # 纳音简算：干两两分组取 1..5，支每六位一轮两两取 1..3。
    value = STEMS.index(pillar[0]) // 2 + BRANCHES.index(pillar[1]) % 6 // 2 + 2
    return "木金水火土"[(value - 1) % 5]


class TestShenshaAudit(unittest.TestCase):
    def test_all_names_and_positions_on_real_birth_times(self):
        seen = set()
        sources = set()
        for instant, gender in birth_samples():
            chart = BirthChart.from_normalized_time(instant, gender)
            with self.subTest(instant=instant):
                pillars = tuple(map(str, chart.pillars))
                expected = _expected(pillars, gender)
                columns = (chart.yearzhu, chart.monthzhu, chart.dayzhu, chart.bihourzhu)
                self.assertEqual([{str(v) for v in col.shensha} for col in columns], expected)
                from_hits = [set() for _ in COLUMNS]
                for hit in chart.natal.shensha:
                    self.assertTrue(hit.basis and hit.sources)
                    self.assertIn(hit.matched, pillars[COLUMNS.index(hit.target)])
                    from_hits[COLUMNS.index(hit.target)].add(str(hit.star))
                    seen.add(hit.star)
                    sources.add((str(hit.star), hit.sources, hit.target))
                self.assertEqual(from_hits, expected)
        self.assertSetEqual(sources, _source_targets())
        self.assertEqual(
            seen, set(Daemon) - {Daemon.Wenchang, Daemon.Tianyi, Daemon.Yangren, Daemon.Mouxing, Daemon.GuchenGuasu}
        )

    def test_consecutive_sanqi(self):
        for dt, count in ((datetime(1985, 10, 15, 12), 3), (datetime(2024, 4, 11, 8), 0)):
            chart = BirthChart.from_normalized_time(
                dt,
                Gender.Male,
                rules=BirthChartRules(sanqi=SanqiMethod.CONSECUTIVE_FORWARD),
            )
            self.assertEqual(sum(hit.star == Daemon.Sanqiguiren for hit in chart.natal.shensha), count)
