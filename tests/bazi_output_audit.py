"""Offline enumeration of finite analysis outputs, separate from calendar input tests.

Run with uv run python -m tests.bazi_output_audit.  --export writes proposed
regression examples to a separate path for review, never to the checked-in baseline.
"""

import argparse
import csv
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from itertools import product
from pathlib import Path
from types import SimpleNamespace

from divicast.birth_chart import LifeStageMethod
from divicast.birth_chart.analysis import BirthChartAnalyzer
from divicast.birth_chart.analysis_enums import Geju
from divicast.birth_chart.birth import ZhuInfo
from divicast.birth_chart.output import _build_chart_analysis_output
from divicast.entities.ganzhi import SixtyJiazi
from divicast.entities.pillars import FourPillars
from tests.bazi_calendar_audit import sexagenary, witness_dates

FIXTURE = Path(__file__).parent / "fixtures" / "bazi_analysis_outputs.csv"
CYCLE = tuple(SixtyJiazi.parse(sexagenary(index)) for index in range(60))
HEADER = (
    "birth",
    "life_stage",
    "pillars",
    "pattern",
    "strength",
    "root_count",
    "strongest",
    "favorable",
    "unfavorable",
)


@dataclass(frozen=True)
class Results:
    patterns: set[tuple[str, str]]
    preferences: set[tuple[str, str, str]]


def read_cases():
    with FIXTURE.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != HEADER:
            raise ValueError(f"unexpected header in {FIXTURE}")
        return list(reader)


def coverage(rows):
    return Results(
        {(r["life_stage"], r["pattern"]) for r in rows},
        {(r["life_stage"], r["favorable"], r["unfavorable"]) for r in rows},
    )


@lru_cache(maxsize=1200)
def _column(index, master, method):
    # The analyzer only reads these columns. It does not consult shensha, gender or calendar data.
    return ZhuInfo(CYCLE[index], day_master=master, shensha=(), stage_method=method)


def _collect_values(values, analysis):
    # Read the report precision, including rounding, rather than storing raw floats.
    report = _build_chart_analysis_output(analysis)
    values["wuxing.total_score"].add(report.wuxing.total_score)
    for element, item in report.wuxing.items.items():
        for field in ("count", "score", "percentage", "balance_label"):
            values[f"wuxing.items.{element}.{field}"].add(getattr(item, field))
    for field in (
        "support_score",
        "opposition_score",
        "support_ratio",
        "day_master_root_count",
        "day_master_root_score",
        "day_master_strength",
        "month_ling_shishen_family",
    ):
        values[f"strength.{field}"].add(getattr(report.strength, field))
    for root in report.strength.day_master_roots:
        values["strength.day_master_roots[].score"].add(root.score)
    for field in ("ten_god_scores", "ten_god_family_scores"):
        for label, score in getattr(report.ten_god, field).items():
            values[f"ten_god.{field}.{label}"].add(score)


def _scan_year(job):
    y, collect_values = job
    values = defaultdict(set)
    analyzer = BirthChartAnalyzer()
    chart = SimpleNamespace()
    first = {}
    for m in range(12):
        dates = witness_dates(y, m)
        month = (12 * y + 2 + m) % 60
        for day, method in product(range(60), LifeStageMethod):
            master = CYCLE[day].gan
            chart.yearzhu, chart.monthzhu, chart.dayzhu = (_column(i, master, method) for i in (y, month, day))
            # Midnight rollover admits 12 ordinary hour pillars plus late Zi.
            # The 23:00 rule adds no distinct four-pillar combinations to this set.
            for h in range(13):
                hour = (day * 12 + h) % 60
                chart.bihourzhu = _column(hour, master, method)
                chart.pillars = FourPillars(CYCLE[y], CYCLE[month], CYCLE[day], CYCLE[hour])
                result = analyzer.analyze(chart)
                if collect_values:
                    _collect_values(values, result)
                favored = "".join(map(str, result.favorability.favorable_elements))
                avoided = "".join(map(str, result.favorability.unfavorable_elements))
                pattern = result.geju.geju.value
                p = (method.value, pattern)
                f = (method.value, favored, avoided)
                if p not in first or f not in first:
                    birth = datetime.combine(dates[day], datetime.min.time()).replace(hour=min(23, 2 * h))
                    row = (
                        birth.isoformat(timespec="hours"),
                        method.value,
                        str(chart.pillars),
                        pattern,
                        str(result.strength.day_master_strength),
                        result.strength.day_master_root_count,
                        str(result.wuxing.strongest),
                        favored,
                        avoided,
                    )
                    first.setdefault(p, row)
                    first.setdefault(f, row)
    return first, values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="new CSV file for manual review")
    parser.add_argument("--values", type=Path, help="list distinct reported scores and labels in a new CSV file")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    first = {}
    values = defaultdict(set)
    jobs = ((y, args.values is not None) for y in range(60))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for result, scores in pool.map(_scan_year, jobs):
            for key, row in result.items():
                first.setdefault(key, row)
            for key, items in scores.items():
                values[key].update(items)
    rows = sorted(set(first.values()), key=lambda row: (row[3], row[1], row[7:], row[0]))
    actual = coverage([dict(zip(HEADER, row, strict=True)) for row in rows])
    for stage in LifeStageMethod:
        seen = {p for s, p in actual.patterns if s == stage}
        pairs = sum(s == stage for s, _, _ in actual.preferences)
        print(
            f"{stage}: {len(seen)} patterns, {pairs} ordered pairs, absent:",
            " ".join(g.value for g in Geju if g.value not in seen),
        )
    if args.values:
        with args.values.open("x", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(("field", "value"))
            for key in sorted(values):
                writer.writerows((key, value) for value in sorted(values[key]))
        print(f"{sum(map(len, values.values()))} distinct field values exported to {args.values}")
    if args.export:
        with args.export.open("x", encoding="utf-8", newline="") as out:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(HEADER)
            writer.writerows(rows)
        print(f"{len(rows)} cases exported to {args.export}")
    else:
        baseline = coverage(read_cases())
        if actual != baseline:
            for field in ("patterns", "preferences"):
                expected, observed = getattr(baseline, field), getattr(actual, field)
                print(field, "missing", sorted(expected - observed), "new", sorted(observed - expected))
            raise SystemExit("review the changed output sets")
        print("The checked-in examples cover the observed sets.")


if __name__ == "__main__":
    main()
