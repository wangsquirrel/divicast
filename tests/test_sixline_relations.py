"""Deterministic 六爻 facts. No inference of strength, success, or actual effect."""

import unittest
from collections import Counter
from itertools import combinations, product

from divicast.entities.ganzhi import Dizhi
from divicast.entities.relative import Relative
from divicast.entities.wuxing import Wuxing
from divicast.sixline import (
    DivinatorySymbol,
    EarthGrowthMethod,
    ElementRelation,
    GroupKind,
    Hexagram,
    LineType,
    MonthDay,
    Progression,
    SixLineRules,
    Source,
    StarBasis,
    TianyiMethod,
    YangrenMethod,
)
from tests.sixline_cases import BRANCHES, HEXAGRAMS, STEMS, WITNESSES, expected_stars

DAY = MonthDay("寅", "甲子")
ELEMENT = dict(zip(BRANCHES, "水土木木土火火土金金土水", strict=True))
LIFE = ["长生", "沐浴", "冠带", "临官", "帝旺", "衰", "病", "死", "墓", "绝", "胎", "养"]


def interaction(first, second):
    order = "木火土金水"
    return ["比和", "生", "克", "被克", "被生"][(order.index(second) - order.index(first)) % 5]


class TestSixLineFacts(unittest.TestCase):
    def _witness(self, name):
        raw = next(row for row in WITNESSES["cases"] if row["id"] == name)
        return DivinatorySymbol.from_line_values(raw["values"], month_day=MonthDay(raw["month"], raw["day"]))

    def test_kun_to_dui_subject_change_and_day_form_punishment(self):
        # 《增删卜易·婚姻章》戌月庚申日，世爻寅化巳，日申。
        c = self._witness("zengshan-kun-dui-marriage")
        self.assertEqual(c.subject.position, 1)
        groups = [g for g in c.relations.groups if g.kind == GroupKind.PUNISHMENT]
        self.assertEqual(len(groups), 1)
        self.assertEqual(
            [(p.source, p.position, str(p.branch)) for p in groups[0].participants],
            [(Source.ORIGIN, 1, "寅"), (Source.TRANSFORMED, 1, "巳"), (Source.DAY, None, "申")],
        )

    def test_qian_to_tai_month_completes_trine_even_with_void_branch(self):
        # 《易冒·局会章》戌建己酉日。寅空不能抹去寅午戌齐支的事实。
        c = self._witness("yimao-qian-tai")
        self.assertTrue(c.line(2).transformed.is_void)
        groups = [g for g in c.relations.groups if g.element == Wuxing.Fire]
        self.assertEqual([g.kind for g in groups], [GroupKind.TRINE])
        self.assertEqual(
            [(p.source, p.position, str(p.branch)) for p in groups[0].participants],
            [(Source.ORIGIN, 2, "午"), (Source.TRANSFORMED, 2, "寅"), (Source.MONTH, None, "戌")],
        )
        self.assertIsNone(groups[0].missing)

    def test_same_branch_in_month_and_day_keeps_both_witnesses(self):
        c = DivinatorySymbol.from_hexagrams("困", "兑", month_day=MonthDay("申", "庚申"))
        groups = [g for g in c.relations.groups if g.kind == GroupKind.PUNISHMENT]
        self.assertCountEqual([g.participants[-1].source for g in groups], [Source.MONTH, Source.DAY])
        for g in groups:
            self.assertEqual(g.participants[:2], (c.subject.origin.point, c.subject.transformed.point))

    def test_trine_does_not_suppress_an_unrelated_pair_at_a_different_position(self):
        c = DivinatorySymbol.from_hexagrams("需", "遁", month_day=MonthDay("戌", "己酉"))
        # 二爻寅化午，四爻也化午。二爻可和月戌齐支，四爻不能借用二爻的寅。
        self.assertEqual(c.line(2).transformed.zhi, Dizhi.Wu)
        self.assertEqual(c.line(4).transformed.zhi, Dizhi.Wu)
        halves = [g for g in c.relations.groups if g.kind == GroupKind.HALF and g.missing == Dizhi.Yin]
        self.assertEqual([g.participants[0] for g in halves], [c.line(4).transformed.point])
        self.assertEqual(halves[0].participants[1].source, Source.MONTH)

    def test_hits_resolve_the_actual_line_and_feed_yongshen_queries(self):
        c = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=DAY)
        hits = c.matching_lines(Dizhi.Mou, Dizhi.Yin)
        self.assertEqual(len(hits), 2)
        self.assertIs(c.resolve_line(hits[0]), c.line(1).transformed)
        self.assertIs(c.resolve_line(hits[1]), c.line(2).origin.fushen)
        for hit in hits:
            self.assertEqual(c.for_yongshen(hit), c.for_yongshen(Wuxing.Wood))
            self.assertNotEqual(c.resolve_line(hit).zhi, c.line(hit.position).origin.zhi)
        for star in c.shensha:
            for hit in star.hits:
                found = c.resolve_line(hit)
                self.assertIs(found.point, hit)
                self.assertEqual(c.for_yongshen(hit), c.for_yongshen(found))
        for hit in c.for_yongshen(hits[0]).yuanshen.hits:
            self.assertEqual(c.resolve_line(hit).wuxing, Wuxing.Water)
        another = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=DAY)
        date = next(p for g in c.relations.groups for p in g.participants if p.position is None)
        for invalid in (another.subject.origin.point, c.line(2).variant.point, date):
            with self.assertRaises(ValueError):
                c.resolve_line(invalid)
            with self.assertRaises(ValueError):
                c.for_yongshen(invalid)
        with self.assertRaises(TypeError):
            c.resolve_line(1)

    def test_bodies_hidden_lines_and_corresponding_positions_all_64(self):
        counts = Counter()
        twice = {}
        for row in HEXAGRAMS.values():
            c = DivinatorySymbol.from_hexagram(row["name"], month_day=DAY)
            positions = row["origin"]
            shi = row["shi"]
            self.assertEqual(c.subject.position, shi)
            self.assertEqual(c.object.position, row["ying"])
            self.assertEqual(c.shi_body_position, "子丑寅卯辰巳午未申酉戌亥".index(positions[shi - 1][1]) % 6 + 1)
            body = ("子丑寅卯辰巳" if c.line(shi).value == 7 else "午未申酉戌亥")[shi - 1]
            self.assertEqual(str(c.guashen), body)
            self.assertEqual(c.guashen_positions, tuple(i for i, x in enumerate(positions, 1) if x[1] == body))
            counts[len(c.guashen_positions)] += 1
            if len(c.guashen_positions) == 2:
                twice[row["name"]] = c.guashen_positions
            for kind, targets, found in (
                ("生", c.chuangzhang, c.chuangzhang_positions),
                ("克", c.xianggui, c.xianggui_positions),
            ):
                expected = {z for z, element in ELEMENT.items() if interaction(ELEMENT[body], element) == kind}
                self.assertEqual(set(map(str, targets)), expected)
                self.assertEqual(found, tuple(i for i, x in enumerate(positions, 1) if x[1] in expected))
            self.assertEqual(set(map(str, c.missing_relatives)), {x[3:] for x in row["hidden"].values()})
            for line in c.lines:
                hidden = line.origin.fushen
                if not hidden:
                    self.assertIsNone(line.flying_to_hidden)
                    continue
                counts["hidden"] += 1
                self.assertEqual(hidden.position, line.position)
                self.assertEqual(str(hidden.source_hexagram), row["palace"])
                self.assertIsNone(hidden.is_object)
                self.assertIsNone(hidden.is_subject)
                self.assertIsNone(hidden.fushen)
                self.assertEqual(hidden.source, Source.HIDDEN)
                self.assertEqual(
                    str(line.flying_to_hidden.element), interaction(str(line.origin.wuxing), str(hidden.wuxing))
                )
                counts["third"] += line.position == 3
        self.assertEqual(counts, {0: 33, 1: 28, 2: 3, "hidden": 56, "third": 16})
        self.assertEqual(twice, {"临": (3, 4), "升": (3, 6), "萃": (1, 6)})

    def test_same_kin_appears_hidden_and_in_a_real_change(self):
        a = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=DAY)
        self.assertEqual(str(a.line(2).origin.fushen.ganzhi), "甲寅")
        self.assertEqual(str(a.line(1).transformed.ganzhi), "己卯")
        self.assertEqual(a.transformed_missing_relatives, (Relative.Wife,))
        self.assertEqual(str(a.line(2).flying_to_hidden.element), "被生")
        self.assertEqual((a.line(2).flying_to_hidden.source, a.line(2).flying_to_hidden.target), (Dizhi.Wu, Dizhi.Yin))
        b = DivinatorySymbol.from_hexagram("未济", month_day=DAY)
        self.assertTrue(b.line(3).origin.is_subject)
        self.assertIsNone(b.line(3).origin.fushen.is_object)
        self.assertEqual(b.object.position, 6)

    def test_all_changed_lines_only(self):
        c = Counter()
        progress = Counter()
        for vs in product(range(6, 10), repeat=6):
            chart = DivinatorySymbol.from_line_values(vs, month_day=DAY)
            moving = tuple(i for i, n in enumerate(vs, 1) if n in (6, 9))
            self.assertEqual(tuple(x.position for x in chart.changes), moving)
            self.assertEqual(chart.moving_count, len(moving))
            self.assertEqual(chart.is_static, not moving)
            self.assertEqual(chart.only_moving is not None, len(moving) == 1)
            self.assertEqual(chart.only_static is not None, len(moving) == 5)
            self.assertEqual(chart.is_all_moving, len(moving) == 6)
            c["both"] += bool(chart.transformed_missing_relatives)
            for pos in chart.lines:
                self.assertEqual(
                    pos.line_type,
                    (LineType.OLD_YIN, LineType.YOUNG_YANG, LineType.YOUNG_YIN, LineType.OLD_YANG)[pos.value - 6],
                )
                self.assertEqual(str(pos.origin.yinyang), "阳" if pos.value % 2 else "阴")
                if not pos.is_changed:
                    self.assertIsNone(pos.change)
                    self.assertIsNone(pos.transformed)
                    self.assertEqual(pos.variant.source, Source.VARIANT)
                    continue
                change = pos.change
                self.assertIs(pos.variant, change.transformed)
                self.assertEqual(change.transformed.source, Source.TRANSFORMED)
                c["moving"] += 1
                left, right = str(pos.origin.zhi), str(pos.variant.zhi)
                want = interaction(ELEMENT[right], ELEMENT[left])
                self.assertEqual(str(change.back.element), want)
                self.assertEqual(change.returns_generation, want == "生")
                self.assertEqual(change.returns_restraint, want == "克")
                self.assertEqual(change.fanyin, abs(BRANCHES.index(left) - BRANCHES.index(right)) == 6)
                self.assertEqual(change.fuyin, left == right)
                self.assertEqual(change.transformed.is_void, right in "戌亥")
                self.assertEqual(change.transformed.is_month_break, right == "申")
                s = ["寅卯", "申酉", "丑辰", "未戌"]
                expected = (
                    Progression.ADVANCE if left + right in s else Progression.RETREAT if right + left in s else None
                )
                self.assertIs(change.progression, expected)
                if expected:
                    progress[left + right] += 1
                c["fanyin"] += change.fanyin
                c["fuyin"] += change.fuyin
                c["feed"] += change.returns_generation
                c["control"] += change.returns_restraint
        self.assertEqual(c, {"moving": 12288, "both": 1656, "fanyin": 512, "fuyin": 512, "feed": 2688, "control": 2688})
        self.assertEqual(progress, dict.fromkeys(["寅卯", "卯寅", "申酉", "酉申", "丑辰", "辰丑", "未戌", "戌未"], 128))

    def test_all_stars_xun_and_both_rule_variants(self):
        seen = Counter()
        for i, month in product(range(60), BRANCHES):
            day = STEMS[i % 10] + BRANCHES[i % 12]
            outputs = []
            for alternate in (False, True):
                rules = (
                    SixLineRules(tianyi=TianyiMethod.GENG_CHOU_WEI, yangren=YangrenMethod.AFTER_LU)
                    if alternate
                    else SixLineRules()
                )
                cast = DivinatorySymbol.from_hexagrams("未济", "中孚", month_day=MonthDay(month, day), rules=rules)
                expected = expected_stars(day, month)
                if alternate:
                    expected["阳刃"] = "卯辰午未午未酉戌子丑"[i % 10]
                    if day[0] == "庚":
                        expected["天乙贵人"] = "丑未"
                self.assertEqual({str(s.star): "".join(map(str, s.branches)) for s in cast.shensha}, expected)
                self.assertEqual(str(cast.xun_start), "甲" + "子戌申午辰寅"[i // 10])
                outputs.append(cast.daemons)
                for s in cast.shensha:
                    key = str(s.star)
                    if key in ("天医", "天喜"):
                        self.assertEqual((s.basis, str(s.reference)), (StarBasis.MONTH_BRANCH, month))
                    elif key in ("天乙贵人", "文昌", "禄神", "阳刃"):
                        self.assertEqual((s.basis, str(s.reference)), (StarBasis.DAY_STEM, day[0]))
                    else:
                        self.assertEqual((s.basis, str(s.reference)), (StarBasis.DAY_BRANCH, day[1]))
                    positions = []
                    for pos in cast.lines:
                        for src, x in (
                            (Source.ORIGIN, pos.origin),
                            (Source.TRANSFORMED, pos.variant if pos.is_changed else None),
                            (Source.HIDDEN, pos.origin.fushen),
                        ):
                            if x and str(x.zhi) in expected[key]:
                                positions.append((src, pos.position, x.zhi))
                    self.assertEqual([(pt.source, pt.position, pt.branch) for pt in s.hits], positions)
            seen.update(str(k) for k in outputs[0] if outputs[0][k] != outputs[1][k])
        self.assertEqual(seen, {"天乙贵人": 72, "阳刃": 360})

    def test_all_branch_pairs_and_growth_methods(self):
        relations = set()
        stages = set()
        for z, h, method in product(BRANCHES, ("乾", "坤"), EarthGrowthMethod):
            a = DivinatorySymbol.from_hexagram(
                h, month_day=MonthDay(z, "甲子"), rules=SixLineRules(earth_growth=method)
            )
            for x in a.lines:
                b = str(x.origin.zhi)
                pair = "".join(sorted((z, b), key=BRANCHES.index))
                relations.add(pair)
                r = x.origin.month
                self.assertEqual(r.same, z == b)
                self.assertEqual(r.clash, pair in ["子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥"])
                self.assertEqual(r.combine, pair in ["子丑", "寅亥", "卯戌", "辰酉", "巳申", "午未"])
                self.assertEqual(r.break_pair, pair in ["子酉", "卯午", "丑辰", "未戌", "寅亥", "巳申"])
                self.assertEqual(r.harm, pair in ["子未", "丑午", "寅巳", "卯辰", "申亥", "酉戌"])
                self.assertEqual(r.punishment, pair in ["子卯", "辰辰", "午午", "酉酉", "亥亥"])
                self.assertEqual(str(r.element), interaction(ELEMENT[z], ELEMENT[b]))
                start = {
                    "木": "亥",
                    "火": "寅",
                    "水": "申",
                    "金": "巳",
                    "土": "申" if method == EarthGrowthMethod.WATER else "寅",
                }[ELEMENT[b]]
                self.assertEqual(str(r.stage), LIFE[(BRANCHES.index(z) - BRANCHES.index(start)) % 12])
                stages.add((method, ELEMENT[b], r.stage))
        self.assertEqual(len(relations), 78)
        self.assertEqual(len(stages), 120)

    def test_only_explicit_use_element(self):
        c = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=DAY)
        actual = c.for_yongshen(c.line(2).origin.fushen)
        self.assertEqual(actual, c.for_yongshen(Wuxing.Wood))
        self.assertEqual(c.for_yongshen(c.subject), c.for_yongshen(c.subject.origin))
        self.assertEqual(c.matching_lines(Dizhi.Yin, Dizhi.Mou), actual.yongshen.hits)
        self.assertEqual(
            [r.element for r in (actual.yongshen, actual.yuanshen, actual.jishen, actual.choushen)],
            [Wuxing.Wood, Wuxing.Water, Wuxing.Metal, Wuxing.Earth],
        )
        self.assertEqual(
            [(p.source, p.position) for p in actual.yongshen.hits], [(Source.TRANSFORMED, 1), (Source.HIDDEN, 2)]
        )
        with self.assertRaises(TypeError):
            c.for_yongshen("木")

    def test_original_pairs_and_triples_preserve_position_and_scope(self):
        # Two separate 子 sources (first line and day) can each complete 申子辰.
        c = DivinatorySymbol.from_hexagram("乾", month_day=MonthDay("巳", "甲子"))
        self.assertEqual(
            [(p.first.position, p.second.position) for p in c.relations.pairs], list(combinations(range(1, 7), 2))
        )
        self.assertTrue(all(g.kind not in (GroupKind.HALF, GroupKind.ARCH) for g in c.relations.groups))
        water = [g for g in c.relations.groups if g.element == Wuxing.Water]
        self.assertEqual(len(water), 2)
        self.assertEqual({tuple(p.position for p in g.participants) for g in water}, {(1, 3, 5), (3, 5, None)})
        punishment = next(g for g in c.relations.groups if g.kind == GroupKind.PUNISHMENT)
        self.assertEqual({str(p.branch) for p in punishment.participants}, set("寅巳申"))
        self.assertTrue(any(p.source == Source.MONTH for p in punishment.participants))
        c = DivinatorySymbol.from_hexagram("姤", month_day=MonthDay("巳", "甲子"))
        self.assertTrue(any(g.kind == GroupKind.HALF and g.missing == Dizhi.Yin for g in c.relations.groups))
        for h in Hexagram:
            c = DivinatorySymbol.from_hexagram(h, moving_lines=[1, 3, 4, 6], month_day=DAY)
            for group in c.relations.groups:
                pts = group.participants
                self.assertNotIn(Source.VARIANT, [p.source for p in pts])
                if group.kind == GroupKind.PUNISHMENT:
                    self.assertIn({str(p.branch) for p in pts}, [set("寅巳申"), set("丑未戌")])
                else:
                    branches = {str(p.branch) for p in pts}
                    if group.missing:
                        branches.add(str(group.missing))
                        self.assertEqual(group.kind == GroupKind.ARCH, str(group.missing) in "子午卯酉")
                    self.assertIn(branches, [set(s) for s in ("申子辰", "巳酉丑", "亥卯未", "寅午戌")])
                if any(p.source == Source.HIDDEN for p in pts):
                    self.assertEqual(sum(p.position is not None for p in pts), 1)
                if any(p.source == Source.TRANSFORMED for p in pts):
                    positions = {p.position for p in pts if p.position is not None}
                    if len(positions) > 1:
                        self.assertIn(positions, ({1, 3}, {4, 6}))
                        self.assertEqual(group.kind, GroupKind.TRINE)
        mixed = DivinatorySymbol.from_hexagram("坤", moving_lines=(1, 3), month_day=DAY)
        self.assertTrue(
            any(
                g.kind == GroupKind.TRINE
                and [(p.position, p.source) for p in g.participants]
                == [(1, Source.ORIGIN), (3, Source.ORIGIN), (3, Source.TRANSFORMED)]
                for g in mixed.relations.groups
            )
        )

    def test_line_and_trigram_fanyin_fuyin_are_distinct(self):
        for h in Hexagram:
            r = DivinatorySymbol.from_hexagram(h, month_day=DAY).relations
            for pair in (r, r.upper, r.lower):
                self.assertFalse(pair.fanyin or pair.fuyin)
        for a, b in ("乾巽", "巽乾", "震兑", "兑震", "坎离", "离坎", "艮坤", "坤艮"):
            c = DivinatorySymbol.from_hexagrams(a, b, month_day=DAY)
            self.assertTrue(c.relations.fanyin)
            self.assertFalse(any(x.fanyin for x in c.changes))
        c = DivinatorySymbol.from_hexagrams("巽", "坤", month_day=DAY)
        self.assertTrue(all(x.fanyin for x in c.changes))
        self.assertFalse(c.relations.fanyin)
        c = DivinatorySymbol.from_hexagrams("乾", "震", month_day=DAY)
        self.assertTrue(c.relations.fuyin)
        self.assertTrue(all(x.fuyin for x in c.changes))
        c = DivinatorySymbol.from_hexagrams("乾", "姤", month_day=DAY)
        self.assertTrue(c.relations.lower.fanyin)
        self.assertFalse(c.relations.upper.fanyin)
        self.assertFalse(c.relations.fanyin)
        self.assertFalse(c.relations.upper.fuyin)
        self.assertFalse(c.line(1).origin.is_void)
        self.assertEqual(c.changes[0].back.element, ElementRelation.RESTRAINS)
        self.assertTrue(c.changes[0].back.combine)

    def test_whole_fanyin_accepts_two_different_opposite_axes(self):
        c = DivinatorySymbol.from_hexagrams("屯", "睽", month_day=DAY)
        self.assertTrue(c.relations.upper.fanyin)  # 坎离
        self.assertTrue(c.relations.lower.fanyin)  # 震兑
        self.assertTrue(c.relations.fanyin)
