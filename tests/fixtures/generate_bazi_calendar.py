"""Rebuild the independent four-pillar term table (not needed to run tests).

Download https://ssd.jpl.nasa.gov/ftp/eph/planets/bsp/de440s.bsp and run:
  uv run --locked --with skyfield==1.55 --with jplephem==2.24 --with numpy==2.5.5 \
    python tests/fixtures/generate_bazi_calendar.py /path/to/de440s.bsp

No Divicast or Tyme calculation is used to make this fixture.
"""
import argparse
import csv
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import file_digest
from pathlib import Path

import numpy as np
from skyfield.api import load, load_file
from skyfield.framelib import ecliptic_frame

KERNEL_SHA256 = "c1c7feeab882263fc493a9d5a5b2ddd71b54826cdf65d8d17a76126b260a49f2"
OUTPUT = Path(__file__).with_name("bazi_de440s_terms.csv")
EIGHT_HOURS = timedelta(hours=8)
UTC8 = timezone(EIGHT_HOURS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path)
    args = parser.parse_args()
    with args.kernel.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != KERNEL_SHA256:
            raise ValueError("Unexpected DE440s kernel")
    months = [(y, m) for y in range(1850, 2150) for m in range(1, 13)]
    ts = load.timescale(builtin=True)
    rows = []
    with closing(load_file(str(args.kernel))) as ephemeris:
        earth, sun = ephemeris["earth"], ephemeris["sun"]
        # Bisection in TT, using geocentric apparent ecliptic longitude of date.
        # Use UTC in the modern reference period. Outside it approximate UTC
        # with UT1 (+08:00), based on Skyfield's historical/predicted Delta T;
        # don't silently project the latest leap-second offset into 1850/2149.
        for start in range(0, len(months), 120):
            block = months[start : start + 120]
            centers = ts.from_datetimes([
                datetime(year, month, day, 12, tzinfo=UTC8)
                for year, month in block for day in (6, 21)
            ]).tt
            target = np.array([(285 + 30 * (m - 1) + k) % 360 for _, m in block for k in (0, 15)])

            def offset(tt):
                _, lon, _ = earth.at(ts.tt_jd(tt)).observe(sun).apparent().frame_latlon(ecliptic_frame)
                return (lon.degrees - target + 180) % 360 - 180

            lo, hi = centers - 4, centers + 4
            if not (np.all(offset(lo) < 0) and np.all(offset(hi) > 0)):
                raise ValueError(f"Unbracketed crossing in {block}")
            for _ in range(27):  # Final bracket narrower than 0.006 seconds.
                mid = (lo + hi) / 2
                later = offset(mid) < 0
                lo, hi = np.where(later, mid, lo), np.where(later, hi, mid)
            crossings = ts.tt_jd((lo + hi) / 2)
            utc8 = [x.astimezone(UTC8).replace(tzinfo=None) for x in crossings.utc_datetime()]
            ut1 = [
                datetime(int(y), int(m), int(d), int(h), int(mi)) + timedelta(seconds=float(sec)) + EIGHT_HOURS
                for y, m, d, h, mi, sec in zip(*crossings.ut1_calendar(), strict=True)
            ]
            for utc, approximate, lon in zip(utc8, ut1, target, strict=True):
                instant = utc if 1972 <= utc.year <= 2026 else approximate
                rows.append((instant.isoformat(timespec="milliseconds"), lon))

    with OUTPUT.open("w", newline="", encoding="ascii") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(("utc8", "longitude"))
        writer.writerows(rows)


if __name__ == "__main__":
    main()
