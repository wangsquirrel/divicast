import csv
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from divicast.birth_chart import BirthChart, BirthChartRules
from divicast.entities.misc import Gender
from tests.bazi_calendar_audit import NEXT_DAY, witness_dates


class TestBirthCalendar(unittest.TestCase):
    def test_hko_almanac_four_pillars(self):
        # HKO 2024 February, including the gap between 立春 and Lunar New Year.
        for timestamp, expected in (
            ("2024-02-04T16:25", "癸卯 乙丑 戊戌 庚申"),
            ("2024-02-04T16:29", "甲辰 丙寅 戊戌 庚申"),
            ("2024-02-10T12:00", "甲辰 丙寅 甲辰 庚午"),
            ("2024-02-29T12:00", "甲辰 丙寅 癸亥 戊午"),
            ("2024-03-01T00:00", "甲辰 丙寅 甲子 甲子"),
        ):
            with self.subTest(timestamp=timestamp):
                chart = BirthChart.from_normalized_time(datetime.fromisoformat(timestamp), Gender.Female)
                self.assertEqual(str(chart.pillars), expected)

    def test_all_clock_boundaries_on_hko_leap_day(self):
        # HKO's Feb 29 civil day is 癸亥. Table 5 gives the hour stems.
        hours = ["壬子", "癸丑", "甲寅", "乙卯", "丙辰", "丁巳", "戊午", "己未", "庚申", "辛酉", "壬戌", "癸亥"]
        midnight = datetime(2024, 2, 29)
        for rules in (None, NEXT_DAY):
            late_day = "甲子" if rules else "癸亥"
            prev_late_day = "癸亥" if rules else "壬戌"
            # Midnight, each odd hour, and the following midnight.
            states = [(0, "癸亥", hours[0])]
            states.extend((2 * i - 1, "癸亥", hours[i]) for i in range(1, 12))
            states.extend(((23, late_day, "甲子"), (24, "甲子", "甲子")))
            previous = (prev_late_day, "壬子")
            for hour, day, hour_name in states:
                at = midnight + timedelta(hours=hour)
                for moment, expected in ((at - timedelta(seconds=1), previous), (at, (day, hour_name))):
                    with self.subTest(moment=moment, rules=rules):
                        chart = BirthChart.from_normalized_time(
                            moment, Gender.Female, rules=BirthChartRules(day_rollover="23:00") if rules else None
                        )
                        self.assertEqual(str(chart.pillars), " ".join(("甲辰", "丙寅", *expected)))
                previous = (day, hour_name)

    def test_official_2024_jie_and_zhongqi(self):
        path = Path(__file__).parent / "fixtures" / "bazi_terms_2024.csv"
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len({row["term"] for row in rows}), 24)
        self.assertEqual(sum(row["month_before"] != row["month_after"] for row in rows), 12)
        for index, row in enumerate(rows):
            utc8 = datetime.fromisoformat(row["naoj_jst"]) - timedelta(hours=1)
            # The official almanac publishes minutes. Avoid assuming its rounding direction.
            for offset, column in ((-2, "month_before"), (2, "month_after")):
                moment = utc8 + timedelta(minutes=offset)
                year = "甲辰" if moment >= datetime(2024, 2, 4, 16, 27) else "癸卯"
                for rules in (None, NEXT_DAY):
                    with self.subTest(term=row["term"], moment=moment, rules=rules):
                        chart = BirthChart.from_normalized_time(
                            moment, Gender.Male, rules=BirthChartRules(day_rollover="23:00") if rules else None
                        )
                        self.assertEqual((str(chart.pillars.year), str(chart.pillars.month)), (year, row[column]))
                        expected_term = rows[index - 1]["term"] if offset < 0 else row["term"]
                        self.assertEqual(chart.natal.solar_month.current_term.name, expected_term)
                        self.assertEqual(chart.at(moment).solar_month.current_term.name, expected_term)

    def test_exhaustive_audit_has_dates_for_all_year_month_day_combinations(self):
        for year in range(60):
            for month in range(12):
                self.assertEqual(len(witness_dates(year, month)), 60, (year, month))

    @unittest.expectedFailure
    def test_1898_bailu_after_transition_before_midnight(self):
        # Tyme 1.5.1 selects the Sep 8 calendar day despite a Sep 7 evening transition.
        chart = BirthChart.from_normalized_time(datetime(1898, 9, 7, 23, 45), Gender.Male)
        self.assertEqual(str(chart.pillars), "戊戌 辛酉 癸酉 甲子")
