"""Check the 12 jie in 1804..2044; print each mismatch and return a failing status.

uv run --locked --with astronomy-engine==2.1.19 python -m tests.audit_bazi_jie
"""

from collections import Counter
from datetime import datetime, timedelta

from astronomy import SearchSunLongitude, Time
from tyme4py.solar import SolarTerm

from divicast.birth_chart.birth import BirthChart
from divicast.entities.misc import Gender
from tests.bazi_calendar_audit import BRANCHES, STEMS, sexagenary


def expected_year_month(year: int, civil_month: int, after: bool) -> tuple[str, str]:
    # January belongs to the preceding solar year, as does February before 立春.
    solar_year = year - (civil_month == 1 or (civil_month == 2 and not after))
    year_index = (solar_year - 1984) % 60
    month_index = (civil_month - 2 - (not after)) % 12
    month_stem = STEMS[(2 * year_index + 2 + month_index) % 10]
    return sexagenary(year_index), month_stem + BRANCHES[(2 + month_index) % 12]


def main() -> int:
    checked = Counter()
    mismatches = Counter()
    for year in range(1804, 2045):
        for month in range(1, 13):
            term = SolarTerm.from_index(year, 2 * month - 1)
            t = term.get_julian_day().get_solar_time()
            tyme = datetime(t.get_year(), t.get_month(), t.get_day(), t.get_hour(), t.get_minute(), t.get_second())
            # 小寒 starts at 285 degrees. Subsequent month-opening terms are 30 degrees apart.
            longitude = (285 + 30 * (month - 1)) % 360
            crossing = SearchSunLongitude(longitude, Time.Make(year, month, 1, 0, 0, 0), 12)
            if crossing is None:
                raise ValueError(f"No solar longitude crossing in {year}-{month:02d}")
            utc8 = crossing.Utc().replace(tzinfo=None) + timedelta(hours=8)
            probes = (
                ("Tyme", tyme - timedelta(seconds=1), False),
                ("Tyme", tyme, True),
                ("Astronomy Engine", utc8 - timedelta(minutes=2), False),
                ("Astronomy Engine", utc8 + timedelta(minutes=2), True),
            )
            for source, moment, after in probes:
                checked[source] += 1
                expected = expected_year_month(year, month, after)
                chart = BirthChart.from_normalized_time(moment, Gender.Male)
                actual = str(chart.pillars.year), str(chart.pillars.month)
                if actual != expected:
                    mismatches[source] += 1
                    print(f"{source} {term.get_name()} {moment}: expected {expected}, got {actual}")
    for source, count in checked.items():
        print(f"{source}: {mismatches[source]} mismatches in {count} probes")
    return int(bool(mismatches))


if __name__ == "__main__":
    raise SystemExit(main())
