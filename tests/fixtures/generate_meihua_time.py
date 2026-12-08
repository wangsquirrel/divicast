"""Rebuild the time-cast fixture from HKO calendar data and fixed hexagram tables."""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import NamedTuple


# Upper and lower trigrams in 先天 order, checked against the external six-line chart below.
NAMES = [row.split() for row in (
    "乾 履 同人 无妄 姤 讼 遁 否",
    "夬 兑 革 随 大过 困 咸 萃",
    "大有 睽 离 噬嗑 鼎 未济 旅 晋",
    "大壮 归妹 丰 震 恒 解 小过 豫",
    "小畜 中孚 家人 益 巽 涣 渐 观",
    "需 节 既济 屯 井 坎 蹇 比",
    "大畜 损 贲 颐 蛊 蒙 艮 剥",
    "泰 临 明夷 复 升 师 谦 坤",
)]
with Path(__file__).with_name("sixline_crosscheck.json").open(encoding="utf-8") as source:
    HEXAGRAMS = json.load(source)["charts"]
BITS = {chart["name"]: bits for bits, chart in HEXAGRAMS.items()}
TRIGRAMS = [BITS[row[i]][:3] for i, row in enumerate(NAMES)]
for upper, row in enumerate(NAMES):
    for lower, name in enumerate(row):
        assert BITS[name] == TRIGRAMS[lower] + TRIGRAMS[upper]

BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
CIVIL_HOURS = "子丑丑寅寅卯卯辰辰巳巳午午未未申申酉酉戌戌亥亥子"
DIGITS = "一二三四五六七八九"
DAYS = [*("初" + n for n in DIGITS + "十"), *("十" + n for n in DIGITS),
        "二十", *("廿" + n for n in DIGITS), "三十"]
MONTHS = ["正", *DIGITS[1:], "十", "十一", "十二"]


class LunarDate(NamedTuple):
    year_branch: str
    month: int
    day: int
    leap: bool = False


class Cast(NamedTuple):
    hour_index: int
    origin: str
    moving: int
    variant: str
    line_values: str


# One lunar month start in each HKO annual conversion table, 2015–2026.
# The July 2025 row is the first day of the intercalary sixth month.
MONTH_STARTS = {
    date(2015, 9, 13): LunarDate("未", 8, 1),
    date(2016, 10, 1): LunarDate("申", 9, 1),
    date(2017, 11, 18): LunarDate("酉", 10, 1),
    date(2018, 12, 7): LunarDate("戌", 11, 1),
    date(2019, 12, 26): LunarDate("亥", 12, 1),
    date(2020, 1, 25): LunarDate("子", 1, 1),
    date(2021, 3, 13): LunarDate("丑", 2, 1),
    date(2022, 4, 1): LunarDate("寅", 3, 1),
    date(2023, 5, 19): LunarDate("卯", 4, 1),
    date(2024, 6, 6): LunarDate("辰", 5, 1),
    date(2025, 7, 25): LunarDate("巳", 6, 1, True),
    date(2026, 8, 13): LunarDate("午", 7, 1),
}
CALENDAR_BOUNDARIES = {
    "乙巳春节": (
        "2025-01-28T22:59:59", "2025-01-28T23:00:00", "2025-01-28T23:59:59",
        "2025-01-29T00:00:00", "2025-01-29T00:59:59", "2025-01-29T01:00:00",
    ),
    "进入闰六月": ("2025-07-24T23:59:59", "2025-07-25T00:00:00"),
    "六月与闰六月": ("2025-06-25T12:00:00", "2025-07-25T12:00:00"),
    "立春": ("2026-02-04T03:59:00", "2026-02-04T04:30:00"),
    "庚子春节": ("2020-01-24T23:59:59", "2020-01-25T00:00:00"),
}


def read_calendar(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"HKO source content differs from the pinned digest for {path}")
    dates = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            civil = datetime.strptime(row["Gregorian Date"], "%d-%b-%y").date()
            branch = row["Chinese year (Gan-Zhi)"].removesuffix("年")[-1]
            month = row["Lunar month"]
            dates[civil] = LunarDate(
                branch, MONTHS.index(month.removeprefix("閏").removesuffix("月")) + 1,
                DAYS.index(row["Lunar Date"]) + 1, month.startswith("閏"),
            )
    return dates


def cast(when, lunar):
    hour = BRANCHES.index(CIVIL_HOURS[when.hour]) + 1
    base = BRANCHES.index(lunar.year_branch) + 1 + lunar.month + lunar.day
    total = base + hour
    origin = NAMES[(base - 1) % 8][(total - 1) % 8]
    moving = total % 6 or 6
    bits = BITS[origin]
    variant = list(bits)
    variant[moving - 1] = "1" if bits[moving - 1] == "0" else "0"
    values = ["7" if bit == "1" else "8" for bit in bits]
    values[moving - 1] = "9" if bits[moving - 1] == "1" else "6"
    return Cast(hour, origin, moving, HEXAGRAMS["".join(variant)]["name"], "".join(values))


def full_cases(dates):
    candidates = defaultdict(list)
    for day, lunar in dates.items():
        for hour in range(0, 24, 2):
            when = datetime.combine(day, time(hour))
            result = cast(when, lunar)
            candidates[result.origin, result.moving].append(when)
    assert len(candidates) == 192

    def lunar_month(when):
        lunar = dates[when.date()]
        return lunar.year_branch, lunar.month, lunar.leap

    # Keep one witness per reachable pair, preferring the least represented lunar month.
    usage = Counter()
    for pair in sorted(candidates):
        when = min(candidates[pair], key=lambda t: usage[lunar_month(t)])
        usage[lunar_month(when)] += 1
        yield "full", when


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hko_2025", type=Path)
    parser.add_argument("hko_2026", type=Path)
    args = parser.parse_args()
    dates = read_calendar(args.hko_2025, "d2c5d752f370d3e583bde4950845fb6b4bfce1e1551da913ad14d655014fb32c")
    dates.update(read_calendar(args.hko_2026, "8b2892b0e04faa632f09ea36ffee29e67b4427b85a18708d907d88d8be452b98"))
    selected = list(full_cases(dates))
    for label, lunar, hour in (("古例观梅", LunarDate("辰", 12, 17), 16),
                              ("古例牡丹", LunarDate("巳", 3, 16), 6)):
        day = next(day for day, fields in dates.items() if fields == lunar)
        selected.append((label, datetime.combine(day, time(hour))))

    dates[date(2020, 1, 24)] = LunarDate("亥", 12, 30)
    for day, lunar in MONTH_STARTS.items():
        if day in dates and dates[day] != lunar:
            raise ValueError(f"HKO lunar dates disagree for {day}")
        dates[day] = lunar
    for label, times in CALENDAR_BOUNDARIES.items():
        selected.extend((label, datetime.fromisoformat(iso)) for iso in times)
    for day, hour in zip(sorted(MONTH_STARTS), range(1, 24, 2), strict=True):
        start = datetime.combine(day, time(hour))
        selected.extend((("时辰交界", start - timedelta(seconds=1)), ("时辰交界", start)))

    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("case", "time_utc8", "year_branch", "lunar_month", "lunar_day", "leap", *Cast._fields))
    for label, when in selected:
        lunar = dates[when.date()]
        writer.writerow((label, when.isoformat(), lunar.year_branch, lunar.month, lunar.day, int(lunar.leap),
                         *cast(when, lunar)))


if __name__ == "__main__":
    main()
