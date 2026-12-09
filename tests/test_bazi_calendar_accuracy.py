"""Four pillars only: independent coverage, term/day boundaries, and public entry."""
import csv
import unittest
from datetime import datetime, time, timedelta
from functools import lru_cache
from unittest.mock import patch

from divicast.birth_chart.birth import BirthChart
from divicast.entities.misc import Gender
from divicast.time_utils import four_pillars_from_tyme, to_solar_time
from tyme4py.util import ShouXingUtil

from tests.bazi_calendar_reference import (
    DAY, FIXTURES, Reference, all_triples, load_terms,
)

SECOND = timedelta(seconds=1)
MINUTE = timedelta(minutes=1)
NEXT_DAY = {"zi_hour": "default_next_day"}


def actual_core(dt, roll_at_23):
    """Same conversion, rule selection and domain mapping as BirthChart.create."""
    lunar_hour = to_solar_time(dt).get_lunar_hour()
    bazi = BirthChart.calc_eightchar(lunar_hour, NEXT_DAY if roll_at_23 else None)
    return tuple(map(str, four_pillars_from_tyme(bazi)))


def astronomical_memo():
    # Test runner may memoize three deterministic scalar ephemeris functions;
    # inputs and outputs are unchanged. Public-entry spot checks below use no patch.
    return patch.multiple(ShouXingUtil, **{
        key: staticmethod(lru_cache(maxsize=32768)(getattr(ShouXingUtil, key)))
        for key in ("calc_qi", "calc_shuo", "qi_accurate2")
    })


class TestBaziCalendarAccuracy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.terms = load_terms()
        cls.ref = Reference(cls.terms)

    def test_reference_contains_witnesses_for_all_year_month_day_triples(self):
        self.assertEqual(7200, len(self.terms))
        self.assertEqual(3600, len(self.ref.jie))
        self.assertEqual(
            [((285 + 15 * i) % 360) for i in range(7200)],
            [lon for _, lon in self.terms],
        )
        self.assertEqual(sorted(set(dt for dt, _ in self.terms)), [dt for dt, _ in self.terms])
        self.assertEqual(all_triples(), self.ref.witness_days().keys())

    def test_public_constructor_with_external_cases(self):
        # 1949-10-01 甲子 from GB/T 33661; 2026 Lichun/CNY from HKO.
        # These strings cross-check the oracle itself, not snapshots from Tyme.
        cases = (
            ("1949-10-01T00:00:00", False, "己丑 癸酉 甲子 甲子"),
            ("2026-02-04T04:01:00", False, "乙巳 己丑 己酉 丙寅"),
            ("2026-02-04T04:03:00", False, "丙午 庚寅 己酉 丙寅"),
            ("2026-02-04T22:59:59", False, "丙午 庚寅 己酉 乙亥"),
            ("2026-02-04T23:00:00", False, "丙午 庚寅 己酉 丙子"),
            ("2026-02-04T23:00:00", True, "丙午 庚寅 庚戌 丙子"),
            ("2026-02-05T00:00:00", False, "丙午 庚寅 庚戌 丙子"),
            ("2026-02-17T12:00:00", False, "丙午 庚寅 壬戌 丙午"),
        )
        for timestamp, roll_at_23, expected in cases:
            dt = datetime.fromisoformat(timestamp)
            with self.subTest(dt=dt, roll_at_23=roll_at_23):
                self.assertEqual(tuple(expected.split()), self.ref.chart(dt, roll_at_23=roll_at_23))
                for gender in (Gender.Male, Gender.Female):
                    chart = BirthChart.create(dt, gender, NEXT_DAY if roll_at_23 else None)
                    self.assertEqual(expected, str(chart.pillars))
                    pillars = (chart.yearzhu, chart.monthzhu, chart.dayzhu, chart.bihourzhu)
                    self.assertEqual(expected, " ".join(str(zhu.sixty_jiazi) for zhu in pillars))

    def test_public_constructor_around_all_2026_official_terms(self):
        with (FIXTURES / "sixline_calendar_2026.csv").open(encoding="utf-8") as f:
            official = list(csv.DictReader(f))
        independent = [(dt, lon) for dt, lon in self.terms if dt.year == 2026]
        self.assertEqual(24, len(official))
        for (crossing, _), row in zip(independent, official, strict=True):
            published = datetime.fromisoformat(row["official_utc08"])
            # Published minute isn't an exact-second truth. Bracket by a full minute.
            self.assertLess(abs(crossing - published), MINUTE)
            for dt in (published - MINUTE, published + MINUTE):
                for roll_at_23 in (False, True):
                    with self.subTest(term=row["term"], dt=dt, roll_at_23=roll_at_23):
                        chart = BirthChart.create(dt, Gender.Male, NEXT_DAY if roll_at_23 else None)
                        self.assertEqual(self.ref.chart(dt, roll_at_23=roll_at_23), tuple(map(str, chart.pillars)))

    def test_all_2026_civil_clock_boundaries(self):
        # Midnight plus 12 two-hour changes per day; compare one second before and at.
        checked = 0
        start = datetime(2026, 1, 1)
        with astronomical_memo():
            for i in range((datetime(2027, 1, 1) - start).days):
                day = (start + i * DAY).date()
                for hour in (0, *range(1, 24, 2)):
                    boundary = datetime.combine(day, time(hour))
                    for dt in (boundary - SECOND, boundary):
                        for roll_at_23 in (False, True):
                            expected = self.ref.chart(dt, roll_at_23=roll_at_23)
                            self.assertEqual(expected, actual_core(dt, roll_at_23), f"{dt=} {roll_at_23=}")
                    checked += 1
        self.assertEqual(4745, checked)


    def test_historical_term_crosses_before_calendar_day(self):
        # Tyme 1.5.1's exact instants land before the calendar's listed day.
        # The independent ephemeris checks the same month transitions separately.
        cases = (
            ("1850-10-08T23:38:12", "乙酉", "丙戌"),
            ("1851-12-07T23:43:45", "己亥", "庚子"),
            ("1862-11-07T23:23:28", "庚戌", "辛亥"),
            ("1867-07-07T23:50:35", "丙午", "丁未"),
            ("1879-01-05T23:50:57", "甲子", "乙丑"),
            ("1883-10-08T23:18:10", "辛酉", "壬戌"),
            ("1884-12-06T23:50:11", "乙亥", "丙子"),
            ("1886-08-07T23:44:02", "乙未", "丙申"),
            ("1895-11-07T23:36:24", "丙戌", "丁亥"),
            ("1898-09-07T23:39:25", "庚申", "辛酉"),
        )
        for timestamp, old, new in cases:
            dt = datetime.fromisoformat(timestamp)
            before = dt - SECOND
            for rules in (None, NEXT_DAY):
                with self.subTest(cutover=timestamp, rules=rules):
                    chart_before = BirthChart.create(before, Gender.Male, rules)
                    chart_after = BirthChart.create(dt, Gender.Male, rules)
                    self.assertEqual((old, new), (str(chart_before.pillars.month), str(chart_after.pillars.month)))
                    self.assertEqual(0, chart_after.term.get_day_index())

    def test_all_1850_to_2149_astronomical_windows(self):
        # ±5 min deliberately separates timing-model differences from wrong
        # year/month or day/hour rules. The exact Tyme policy has its own tests.
        first = self.ref.cutovers[0]
        checks = 0
        with astronomical_memo():
            for crossing, lon in self.terms:
                for dt in (crossing - 5 * MINUTE, crossing + 5 * MINUTE):
                    dt = dt.replace(microsecond=0)
                    if dt < first:  # DE440s does not include 大雪 1849.
                        continue
                    for roll_at_23 in (False, True):
                        self.assertEqual(
                            self.ref.chart(dt, roll_at_23=roll_at_23),
                            actual_core(dt, roll_at_23),
                            f"{dt=} {lon=} {roll_at_23=}",
                        )
                        checks += 1
        self.assertEqual(28798, checks)
