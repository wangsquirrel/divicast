"""Independent timestamp -> four-pillar oracle for tests; no Divicast/Tyme imports."""
import csv
from bisect import bisect_right
from datetime import date, datetime, time, timedelta
from pathlib import Path

FIXTURES = Path(__file__).with_name("fixtures")
DAY = timedelta(days=1)
DAY_ANCHOR = date(1949, 10, 1)  # 甲子, GB/T 33661—2017 §6.3.2
# HKO stemsandbranches: 甲己、乙庚、丙辛、丁壬、戊癸, respectively.
FIRST_MONTH_STEM = (2, 4, 6, 8, 0)
FIRST_HOUR_STEM = (0, 2, 4, 6, 8)
STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
CYCLE = tuple(STEMS[i % 10] + BRANCHES[i % 12] for i in range(60))
INDEX = {name: i for i, name in enumerate(CYCLE)}


def load_terms():
    with (FIXTURES / "bazi_de440s_terms.csv").open(encoding="ascii", newline="") as source:
        return [(datetime.fromisoformat(row["utc8"]), int(row["longitude"])) for row in csv.DictReader(source)]


def cycle_day(day):
    return (day - DAY_ANCHOR).days % 60


def month_name(year_index, month_index):
    return STEMS[(FIRST_MONTH_STEM[year_index % 5] + month_index) % 10] + BRANCHES[(month_index + 2) % 12]


def hour_name(stem_day, branch):
    return STEMS[(FIRST_HOUR_STEM[stem_day % 5] + branch) % 10] + BRANCHES[branch]


class Reference:
    def __init__(self, terms):
        self.jie = [(dt, lon) for dt, lon in terms if (lon - 285) % 30 == 0]
        self.cutovers = [dt for dt, _ in self.jie]

    def year_month(self, dt):
        previous = bisect_right(self.cutovers, dt) - 1
        if previous < 0:
            raise ValueError("Before first reference jie")
        crossing, lon = self.jie[previous]
        month_index = (lon - 315) % 360 // 30  # 寅 = 0, 丑 = 11
        year_index = (crossing.year - (month_index == 11) - 1984) % 60
        return year_index, month_index

    def chart(self, dt, *, roll_at_23=False):
        year, month = self.year_month(dt)
        civil_day = cycle_day(dt.date())
        hour_day = (civil_day + (dt.hour == 23)) % 60
        day = hour_day if roll_at_23 else civil_day
        hour = ((dt.hour + 1) // 2) % 12
        return CYCLE[year], month_name(year, month), CYCLE[day], hour_name(hour_day, hour)

    def witness_days(self):
        """First full day for each valid (year-cycle, solar month, day-cycle).

        Keep an entire civil date one day inside both term cutovers so that these
        witnesses do not depend on second-scale astronomical model differences.
        Crossings themselves are assessed separately.
        """
        seen = {}
        for ((start, _), (end, _)) in zip(self.jie, self.jie[1:]):
            day = start.date() + 2 * DAY
            stop = end.date() - DAY
            while day < stop:
                dt = datetime.combine(day, time.min)
                year, month = self.year_month(dt)
                seen.setdefault((year, month, cycle_day(day)), day)
                day += DAY
        return seen


def all_triples():
    return {(year, month, day) for year in range(60) for month in range(12) for day in range(60)}
