"""Offline exhaustive BirthChart audit. Run with uv run python -m tests.bazi_calendar_audit."""

from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, time
from os import cpu_count

from divicast.birth_chart import BirthChart, BirthChartRules
from divicast.entities.misc import Gender

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
# Hong Kong Observatory, February 2024 almanac: February 29 was 癸亥.
JIAZI = date(2024, 3, 1)
NEXT_DAY = {"zi_hour": "default_next_day"}


def sexagenary(index: int) -> str:
    return STEMS[index % 10] + BRANCHES[index % 12]


def witness_dates(year_index: int, month_index: int) -> dict[int, date]:
    """One Gregorian date for each day pillar in this solar year/month pair."""
    # February (寅) through the following January (丑). Days 10..28 lie
    # between the two month-opening jie throughout the chosen centuries.
    month = (month_index + 1) % 12 + 1
    dates = {}
    for cycle in range(4):
        year = 1804 + year_index + 60 * cycle + (month == 1)
        for day in range(10, 29):
            civil = date(year, month, day)
            dates.setdefault((civil - JIAZI).days % 60, civil)
    if dates.keys() != set(range(60)):
        raise AssertionError(f"Incomplete day witnesses for {year_index=}, {month_index=}")
    return dates


def audit_year(year_index: int) -> tuple[int, int]:
    year = sexagenary(year_index)  # 1804 was a 甲子 year.
    # Partition by year pillar so workers can count distinct complete outputs locally.
    observed = [set(), set()]
    policies = (BirthChartRules(), BirthChartRules(day_rollover="23:00"))
    for month_index in range(12):
        # HKO table 4: the five possible 寅 stems are 丙戊庚壬甲.
        month = STEMS[(2 * year_index + 2 + month_index) % 10] + BRANCHES[(2 + month_index) % 12]
        for day_index, civil in witness_dates(year_index, month_index).items():
            for hour in (*range(0, 24, 2), 23):
                moment = datetime.combine(civil, time(hour))
                branch = ((hour + 1) // 2) % 12
                # HKO table 5; both policies start the next 子 hour at 23.
                hour_stem = (2 * (day_index + (hour == 23)) + branch) % 10
                hour_name = STEMS[hour_stem] + BRANCHES[branch]
                for policy, rules in enumerate(policies):
                    # At 23:00 rollover, the 60 late 子 samples cover all
                    # 60 possible 子 day/hour pairs for this year/month.
                    early_rollover = rules.day_rollover == "23:00"
                    if early_rollover and hour == 0:
                        continue
                    day = sexagenary(day_index + (hour == 23 and early_rollover))
                    expected = (year, month, day, hour_name)
                    chart = BirthChart.from_normalized_time(moment, Gender.Male, rules=rules)
                    actual = tuple(map(str, chart.pillars))
                    if actual != expected:
                        raise AssertionError(f"{moment} {rules=}: expected {expected}, got {actual}")
                    observed[policy].add(actual)
    counts = len(observed[0]), len(observed[1])
    if counts != (12 * 60 * 13, 12 * 60 * 12):
        raise AssertionError(f"{year}: incomplete output sets {counts}")
    return counts


def main():
    with ProcessPoolExecutor(max_workers=min(8, cpu_count() or 1)) as pool:
        counts = list(pool.map(audit_year, range(60)))
    default, next_day = map(sum, zip(*counts, strict=True))
    print(f"Verified {default:,} distinct default charts and {next_day:,} distinct 23:00-rollover charts.")


if __name__ == "__main__":
    main()
