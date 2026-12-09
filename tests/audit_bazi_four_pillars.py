"""Offline exhaustive regression: uv run --locked python -m tests.audit_bazi_four_pillars."""
import argparse
from datetime import datetime, time
from multiprocessing import Pool
from os import cpu_count

from divicast.birth_chart.birth import BirthChart
from divicast.entities.misc import Gender

from tests.bazi_calendar_reference import Reference, all_triples, load_terms
from tests.test_bazi_calendar_accuracy import NEXT_DAY, actual_core, astronomical_memo

REF = Reference(load_terms())
# One canonical time for each double-hour + the late Zi hour.
HOURS = (0, *range(2, 24, 2), 23)


def _validate_month(payload):
    days, full = payload
    seen = (set(), set())
    with astronomical_memo():
        for day in days:
            for hour in HOURS:
                dt = datetime.combine(day, time(hour))
                for mode in (False, True):
                    if full:
                        chart = BirthChart.create(dt, Gender.Male, NEXT_DAY if mode else None)
                        got = tuple(map(str, chart.pillars))
                    else:
                        got = actual_core(dt, mode)
                    want = REF.chart(dt, roll_at_23=mode)
                    if got != want:
                        raise AssertionError(f"{dt.isoformat()} roll_at_23={mode}: expected {want}, got {got}")
                    seen[mode].add(got)
    return tuple(map(len, seen))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=min(4, cpu_count() or 1))
    parser.add_argument("--full-chart", action="store_true", help="Run BirthChart.create for every witness")
    args = parser.parse_args()
    days = REF.witness_days()
    missing = all_triples() - days.keys()
    if missing or len(days) != 43200:
        raise AssertionError(f"Missing {len(missing)} reference triples")
    groups = {}
    for (year, month, _), day in days.items():
        groups.setdefault((year, month), []).append(day)
    # Groups are disjoint in (year pillar, month pillar) by construction.
    midnight = late_zi = 0
    if args.workers < 1:
        parser.error("--workers must be positive")
    with Pool(args.workers) as pool:
        for a, b in pool.imap_unordered(_validate_month, [(g, args.full_chart) for g in groups.values()], 4):
            midnight += a
            late_zi += b
    if (midnight, late_zi) != (561600, 518400):
        raise AssertionError(f"Unexpected unique charts: {midnight}, {late_zi}")
    print(f"PASS: {len(days) * len(HOURS) * 2:,} timestamp/rule replays; "
          f"{midnight:,} distinct by 00:00, {late_zi:,} by 23:00; "
          f"entry={'BirthChart.create' if args.full_chart else 'BirthChart core'}")


if __name__ == "__main__":
    main()
