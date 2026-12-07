"""Offline coin × calendar verification; no Tyme calls in the expected-value model."""

import csv
import unittest
from bisect import bisect_right
from datetime import date, datetime, timedelta
from itertools import product
from pathlib import Path

from divicast.sixline import DivinatorySymbol, to_standard_format
from tests.test_sixline_crosscheck import DATA, HEXAGRAMS, KINSHIPS, ORIGIN, VARIANT
from tests.test_sixline_witnesses import WITNESSES

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
STYLES = ("default_next_day", "lunar_sect2_day_same")
HKO_JIAZI = date(2026, 12, 16)
START = datetime(2026, 1, 1)
END = datetime(2027, 1, 1)
SECOND = timedelta(seconds=1)
BUFFER = timedelta(minutes=5)
CAST = (3, 1, 1, 1, 1, 0)
FIXTURE = Path(__file__).parent / "fixtures" / "sixline_calendar_2026.csv"
with FIXTURE.open(encoding="utf-8") as file:
    TERMS = tuple(csv.DictReader(file))
JIE = tuple(row for row in TERMS if row["month_before"] != row["month_after"])
OFFICIAL_MINUTES = tuple(datetime.fromisoformat(row["official_utc08"]) for row in JIE)
PINNED_SECONDS = tuple(datetime.fromisoformat(row["tyme_1_3_4_utc08"]) for row in JIE)
CLOCK_HOURS = (0, *range(1, 24, 2))
CLOCK_BOUNDARIES = tuple(
    START + timedelta(days=day, hours=hour)
    for day in range((END - START).days)
    for hour in CLOCK_HOURS
)


def sexagenary(index):
    return STEMS[index % 10] + BRANCHES[index % 12]


def expected_pillars(now, style, jie_times):
    n = bisect_right(jie_times, now)
    branch = "子" if not n else JIE[n - 1]["month_after"]
    # Jan starts in the 乙巳 solar year. 立春, the second Jie here, starts 丙午.
    year = "乙巳" if n < 2 else "丙午"
    offset = (BRANCHES.index(branch) - 2) % 12
    # 五虎遁: 甲己→丙寅, 乙庚→戊寅, 丙辛→庚寅, 丁壬→壬寅, 戊癸→甲寅.
    month = STEMS[((STEMS.index(year[0]) % 5 + 1) * 2 + offset) % 10] + branch

    civil = (now.date() - HKO_JIAZI).days
    zi = now.hour == 23
    day = sexagenary(civil + (zi and style == STYLES[0]))
    hour_branch = ((now.hour + 1) // 2) % 12
    # 五鼠遁; both supported policies start the next day's 子 hour at 23:00.
    hour = STEMS[((civil + zi) % 5 * 2 + hour_branch) % 10] + BRANCHES[hour_branch]
    return year, month, day, hour


def create(now, style, counts, side="back"):
    return DivinatorySymbol.create(
        now=now, coin_counts=counts, coin_side=side, calc_rules={"zi_hour": style},
    )


def cast_reference(back):
    a = "".join(str(ORIGIN[x]) for x in back)
    b = "".join(str(VARIANT[x]) for x in back)
    return a, b, HEXAGRAMS[a], HEXAGRAMS[b]


def packed(line):
    return f"{line.gan}{line.zhi}{line.wuxing}{line.relative}"


class TestSixlinePartition(unittest.TestCase):
    def check_calendar(self, chart, now, style, jie_times):
        year, month, day, hour = expected_pillars(now, style, jie_times)
        self.assertEqual(str(chart.bazi), " ".join((year, month, day, hour)))
        void, spirits = DATA["calendar_by_day"][day]
        self.assertEqual("".join(map(str, chart.kongwang)), void)
        self.assertEqual(tuple(map(str, chart.six_denties)),
                         tuple(name.replace("螣", "腾") for name in spirits))
        huagai = next(value for name, value in chart.daemons.items() if str(name) == "华盖")
        self.assertEqual("".join(map(str, huagai)), WITNESSES["huagai"]["expected_by_day_branch"][day[1]])

    def check_cast(self, chart, back, ref, *, detailed=False):
        a, b, base, variant = ref
        self.assertEqual(chart.line_values, tuple(x + 6 for x in back))
        self.assertEqual((str(chart.origin_hexagram), str(chart.variant_hexagram)),
                         (base["name"], variant["name"]))
        self.assertEqual(tuple(i for i, line in enumerate(chart.lines, 1) if line.is_changed),
                         tuple(i for i, (x, y) in enumerate(zip(a, b, strict=True), 1) if x != y))
        if not detailed:
            return
        palace = base["palace"]
        self.assertEqual(str(chart.origin_hexagram.belongs_to_trigram()), palace)
        for i, (line, original, changed) in enumerate(zip(chart.lines, base["origin"], variant["origin"], strict=True), 1):
            self.assertEqual(packed(line.origin), original)
            self.assertEqual(packed(line.variant), changed[:3] + KINSHIPS[palace][changed[2]])
            self.assertEqual((line.origin.line.num, line.variant.line.num), (int(a[i - 1]), int(b[i - 1])))
            self.assertEqual((line.origin.is_subject, line.origin.is_object), (i == base["shi"], i == base["ying"]))
            hidden = line.origin.fushen
            self.assertEqual(packed(hidden) if hidden else None, base["hidden"].get(str(i)))

    def test_2026_clock_and_solar_calendar_partition(self):
        self.assertEqual((len(TERMS), len(JIE), len(CLOCK_BOUNDARIES)), (24, 12, 4745))
        before_exact = {term + offset for term in PINNED_SECONDS for offset in (-SECOND, timedelta(0), SECOND)}
        candidates = before_exact | {
            moment + offset for moment in CLOCK_BOUNDARIES for offset in (-SECOND, timedelta(0))
            if START <= moment + offset < END
        } | {END - SECOND}
        days = {style: set() for style in STYLES}
        ref = cast_reference(CAST)
        # At every clock boundary, and immediately before it, exercise the publicly used time + coins factory.
        # Exact Jie seconds are a dependency regression, not an independent astronomy claim.
        for now in sorted(candidates):
            for style in STYLES:
                with self.subTest(now=now, rule=style):
                    chart = create(now, style, CAST)
                    self.check_calendar(chart, now, style, PINNED_SECONDS)
                    self.check_cast(chart, CAST, ref)
                    days[style].add(str(chart.bazi.day))
        self.assertTrue(all(len(values) == 60 for values in days.values()))

    def test_official_solar_terms_and_non_switches(self):
        # Official tables quote minutes. Probe ±5 minutes, not the fabricated exact second.
        ref = cast_reference(CAST)
        for row in TERMS:
            center = datetime.fromisoformat(row["official_utc08"])
            for now, branch in ((center - BUFFER, row["month_before"]), (center + BUFFER, row["month_after"])):
                for style in STYLES:
                    with self.subTest(term=row["term"], now=now, rule=style):
                        chart = create(now, style, CAST)
                        self.check_calendar(chart, now, style, OFFICIAL_MINUTES)
                        self.assertEqual(str(chart.bazi.month.zhi), branch)
                        self.check_cast(chart, CAST, ref)

    def test_all_coins_through_real_time_at_crossing_rule_states(self):
        # These instants jointly distinguish 丑日/寅日, 23:00/00:00, and 芒种 month rollover.
        moments = (
            datetime(2026, 6, 5, 23, 48, 3),
            datetime(2026, 6, 5, 23, 48, 4),
            datetime(2026, 6, 8, 22, 59, 59),
            datetime(2026, 6, 8, 23),
            datetime(2026, 6, 8, 23, 59, 59),
            datetime(2026, 6, 9),
        )
        pairs = set()
        # Back and text are complementary representations of all 4^6 physical results.
        for back in product(range(4), repeat=6):
            ref = cast_reference(back)
            pairs.add(ref[:2])
            sides = (("back", back), ("text", tuple(3 - count for count in back)))
            for ni, now in enumerate(moments):
                for style in STYLES:
                    for side, counts in sides:
                        with self.subTest(now=now, rule=style, side=side, counts=counts):
                            chart = create(now, style, counts, side)
                            self.check_calendar(chart, now, style, PINNED_SECONDS)
                            self.check_cast(chart, back, ref, detailed=ni == 0)
                            if ni == 0:
                                wire = to_standard_format(chart)
                                self.assertEqual(wire.casting.coin_side, side)
                                self.assertEqual(tuple(wire.casting.values), counts)
        self.assertEqual(len(pairs), 4096)
