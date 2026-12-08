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
from importlib.metadata import distribution
from pathlib import Path

from skyfield.api import load, load_file
from skyfield.framelib import ecliptic_frame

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
        print("term,tyme_utc08,de421_utc08,de421_minus_tyme_seconds")
        for i, row in enumerate(csv.DictReader(data)):
            if not row["tyme_1_3_4_utc08"]:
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
            calculated = center + timedelta(seconds=(lo + hi) / 2)
            tyme = datetime.fromisoformat(row["tyme_1_3_4_utc08"]).replace(tzinfo=BEIJING)
            delta = (calculated - tyme).total_seconds()
            print(f"{row['term']},{tyme.isoformat()},{calculated.isoformat(timespec='milliseconds')},{delta:.1f}")


if __name__ == "__main__":
    main()
