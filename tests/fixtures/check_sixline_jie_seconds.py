"""Optional audit, not part of unit tests. Compare Tyme cutovers to DE421.

Run from the project root:
    uv run --locked --with skyfield==1.55 --with skyfield-data==7.0.0 \
        --with jplephem==2.24 --with numpy==2.5.5 \
        python tests/fixtures/check_sixline_jie_seconds.py
"""

import csv
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import file_digest
from importlib.metadata import distribution, version
from math import ceil
from pathlib import Path

from skyfield.api import load, load_file
from skyfield.framelib import ecliptic_frame
from tyme4py.solar import SolarTerm

HERE = Path(__file__).parent
BEIJING = timezone(timedelta(hours=8))
DE421_SHA256 = "a20a7139da04cbc462454634918e9a9ca69127044e2cc9d4f9c16e238d2deedc"


def main():
    path = distribution("skyfield-data").locate_file("skyfield_data/data/de421.bsp")
    with path.open("rb") as binary:
        if file_digest(binary, "sha256").hexdigest() != DE421_SHA256:
            raise ValueError("Unexpected DE421 kernel")
    # No Earth rotation orientation data: geocentric, not topocentric.
    ts = load.timescale(builtin=True)
    with closing(load_file(str(path))) as eph, (HERE / "sixline_calendar_2026.csv").open(encoding="utf-8") as data:
        tyme_version = version("tyme4py")
        print("term,tyme_version,tyme_utc08,de421_utc08,tyme_minus_de421_seconds,tyme_minus_de421_cutover_seconds")
        for i, row in enumerate(csv.DictReader(data)):
            if row["month_before"] == row["month_after"]:
                continue
            center = datetime.fromisoformat(row["official_utc08"]).replace(tzinfo=BEIJING)
            target = (285 + i * 15) % 360

            def offset(seconds):
                t = ts.from_datetime(center + timedelta(seconds=seconds))
                lon = eph["earth"].at(t).observe(eph["sun"]).apparent().frame_latlon(ecliptic_frame)[1].degrees
                return (lon - target + 180) % 360 - 180

            lo, hi = -180.0, 180.0
            if not offset(lo) < 0 < offset(hi):
                raise ValueError(f"Root not bracketed: {row['term']}")
            while hi - lo > 0.01:
                mid = (lo + hi) / 2
                if offset(mid) < 0:
                    lo = mid
                else:
                    hi = mid
            root_seconds = (lo + hi) / 2
            calculated = center + timedelta(seconds=root_seconds)
            solar_time = SolarTerm.from_name(center.year, row["term"]).get_julian_day().get_solar_time()
            tyme = datetime(
                solar_time.get_year(), solar_time.get_month(), solar_time.get_day(),
                solar_time.get_hour(), solar_time.get_minute(), solar_time.get_second(), tzinfo=BEIJING,
            )
            delta = (tyme - calculated).total_seconds()
            first_second = center + timedelta(seconds=ceil(root_seconds))
            cutover_delta = int((tyme - first_second).total_seconds())
            print(
                f"{row['term']},{tyme_version},{tyme.isoformat()},{calculated.isoformat(timespec='milliseconds')},"
                f"{delta:.3f},{cutover_delta}"
            )


if __name__ == "__main__":
    main()
