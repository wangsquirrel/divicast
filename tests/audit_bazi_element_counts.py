"""Offline check of distinct natal element-count vectors against real birth times."""

import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, time
from itertools import product
from pathlib import Path

from divicast.birth_chart import BirthChart, Gender
from tests.bazi_calendar_audit import BRANCHES, STEMS, sexagenary, witness_dates

ELEMENTS = "木火土金水"
# 天干、地支、支中藏干的五行。数量与角色次序无关，取法参见 docs/bazi_output_coverage.md。
HIDDEN = ("水", "土水金", "木火土", "木", "土木水", "火金土", "火土", "土火木", "金水土", "金", "土金火", "水木")


def _column(index):
    stem, branch = sexagenary(index)
    i = BRANCHES.index(branch)
    parts = ("木木火火土土金金水水"[STEMS.index(stem)], "水土木木土火火土金金土水"[i], HIDDEN[i])
    return tuple(part.count(element) for part in parts for element in ELEMENTS)


def _add(left, right):
    return tuple(a + b for a, b in zip(left, right, strict=True))


def _witnesses():
    columns = [_column(i) for i in range(60)]
    first = {}
    for year, month in product(range(60), range(12)):
        ym = _add(columns[year], columns[(year * 12 + 2 + month) % 60])
        for day in range(60):
            ymd = _add(ym, columns[day])
            for hour in range(13):
                counts = _add(ymd, columns[(day * 12 + hour) % 60])
                first.setdefault(counts, (year, month, day, hour))
    return first


def _check(group):
    (year, month), rows = group
    dates = witness_dates(year, month)
    for counts, day, hour in rows:
        birth = datetime.combine(dates[day], time(min(hour * 2, 23)))
        natal = BirthChart.from_normalized_time(birth, Gender.Male).natal
        actual = tuple(getattr(row, field) for field in ("stems", "branches", "hidden_stems") for row in natal.elements)
        if actual != counts:
            raise AssertionError(f"{birth} {natal.pillars}: {actual} != {counts}")
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="optional new CSV file with counts only")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    first = _witnesses()
    groups = {}
    for counts, (year, month, day, hour) in first.items():
        groups.setdefault((year, month), []).append((counts, day, hour))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        verified = sum(pool.map(_check, groups.items()))
    sizes = tuple(len({v[i : i + 5] for v in first}) for i in (0, 5, 10))
    visible = len({_add(v[:5], v[5:10]) for v in first})
    if (verified, sizes, visible) != (69106, (70, 70, 336), 485):
        raise AssertionError(f"review changed count sets: {verified=}, {sizes=}, {visible=}")
    print(f"Verified {verified} joint vectors, {sizes} per source, {visible} visible distributions")
    if args.export:
        with args.export.open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow([source + e for source in ("明干", "地支", "藏干", "明干与地支合计") for e in ELEMENTS])
            for counts in sorted(first):
                writer.writerow(counts + _add(counts[:5], counts[5:10]))


if __name__ == "__main__":
    main()
