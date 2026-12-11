"""Audit the equation of time against JPL DE421 at noon UT1 on each month's 15th.

uv run --locked --group test --with skyfield==1.55 --with skyfield-data==7.0.0 \
    python tests/fixtures/check_bazi_solar_clock.py
"""

from contextlib import closing
from datetime import UTC, datetime
from importlib.metadata import distribution

from skyfield.api import load, load_file

from divicast.birth_chart.local_time import _equation_of_time_seconds


def main():
    dates = [datetime(y, m, 15, 12, tzinfo=UTC) for y in range(1900, 2051) for m in range(1, 13)]
    path = distribution("skyfield-data").locate_file("skyfield_data/data/de421.bsp")
    # Match the production approximation UTC ≈ UT1. Skyfield's extrapolated
    # pre-1972 UTC offset would otherwise enter the reference as an extra clock shift.
    times = load.timescale(builtin=True).ut1([d.year for d in dates], [d.month for d in dates], 15, 12)
    with closing(load_file(str(path))) as eph:
        apparent = eph["earth"].at(times).observe(eph["sun"]).apparent()
        ra, _, _ = apparent.radec(epoch="date")
        # At mean solar noon the equation of time is the Sun's Greenwich hour angle.
        reference = ((times.gast - ra.hours + 12) % 24 - 12) * 3600
    errors = [abs(_equation_of_time_seconds(dt) - value) for dt, value in zip(dates, reference, strict=True)]
    index = errors.index(max(errors))
    print(f"{len(dates)} samples; maximum difference {errors[index]:.3f} seconds on {dates[index].date()}")
    if errors[index] > 5:
        raise AssertionError("equation of time differs from DE421 by more than five seconds")


if __name__ == "__main__":
    main()
