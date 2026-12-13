"""按十干、十二支和五虎遁核对原局与动态干支。来源见 docs/bazi_chart_api.md。"""

import unittest
from datetime import datetime, timedelta
from itertools import product

from divicast.birth_chart import BirthChart, Gender
from divicast.entities.ganzhi import Dizhi, Tiangan

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
MONTHS = "寅卯辰巳午未申酉戌亥子丑"
CYCLE = [STEMS[i % 10] + BRANCHES[i % 12] for i in range(60)]


def _palace(year, month, hour, body):
    # 命宫从子逆布节月、顺排时辰至卯，身宫从子顺布节月、逆排时辰至酉。
    pos = MONTHS.index(month[1]) * (1 if body else -1)
    clock = BRANCHES.index(hour[1])
    while BRANCHES[clock] != ("酉" if body else "卯"):
        clock = (clock + 1) % 12
        pos += -1 if body else 1
    branch = BRANCHES[pos % 12]
    first = "丙戊庚壬甲"[STEMS.index(year[0]) % 5]
    return STEMS[(STEMS.index(first) + MONTHS.index(branch)) % 10] + branch


def _other(symbol, pairs):
    return next(pair.replace(symbol, "") for pair in pairs.split() if symbol in pair)


class TestBirthReferenceTables(unittest.TestCase):
    def test_ten_gods_and_life_stages(self):
        gods = ["比肩", "劫财", "食神", "伤官", "偏财", "正财", "七杀", "正官", "偏印", "正印"]
        stages = ["长生", "沐浴", "冠带", "临官", "帝旺", "衰", "病", "死", "墓", "绝", "胎", "养"]
        for i, master in enumerate(STEMS):
            for j, other in enumerate(STEMS):
                index = 2 * ((j // 2 - i // 2) % 5) + (i + j) % 2
                self.assertEqual(str(Tiangan[master].get_shishen(Tiangan[other])), gods[index])
            ring = BRANCHES if i % 2 == 0 else BRANCHES[::-1]
            first = ring.index("亥午寅酉寅酉巳子申卯"[i])
            for branch, stage in zip(ring[first:] + ring[:first], stages, strict=True):
                self.assertEqual(str(Tiangan[master].get_twelve_zhangsheng(Dizhi[branch])), stage)

    def test_month_hour_and_day_coverage(self):
        instants = [datetime(y, m, 16, h) for y, m, h in product(range(1991, 1996), range(1, 13), range(0, 24, 2))]
        instants.extend(datetime(1990, 1, 1, 12) + timedelta(days=d) for d in range(60))
        months, days = set(), set()
        for dt in instants:
            with self.subTest(instant=dt):
                n = BirthChart.from_normalized_time(dt, Gender.Male).natal
                y, m, d, h = map(str, n.pillars)
                months.add((m, h[1]))
                days.add(d)
                self.assertEqual(str(n.minggong), _palace(y, m, h, False))
                self.assertEqual(str(n.shengong), _palace(y, m, h, True))
                self.assertEqual(str(n.taiyuan), CYCLE[(CYCLE.index(m) - 9) % 60])
                self.assertEqual(
                    str(n.taixi),
                    _other(d[0], "甲己 乙庚 丙辛 丁壬 戊癸") + _other(d[1], "子丑 寅亥 卯戌 辰酉 巳申 午未"),
                )
                start = CYCLE.index(d) // 10 * 10
                self.assertEqual(str(n.day.xun), CYCLE[start])
                self.assertEqual(set(map(str, n.day.xun_void)), set(BRANCHES) - set("".join(CYCLE[start : start + 10])))
        self.assertEqual(len(months), 720)
        self.assertEqual(days, set(CYCLE))

    def test_hidden_stems_members_and_main(self):
        for branch, hidden in zip(
            BRANCHES,
            ["癸", "己辛癸", "甲丙戊", "乙", "戊乙癸", "丙戊庚", "丁己", "己丁乙", "庚壬戊", "辛", "戊辛丁", "壬甲"],
            strict=True,
        ):
            values = [str(c.gan) for c in Dizhi[branch].canggan()]
            self.assertCountEqual(values, hidden)
            self.assertEqual(values[0], hidden[0])
