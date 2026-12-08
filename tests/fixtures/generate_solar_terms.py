"""Print the packaged DE421 solar terms CSV on stdout.

uv run --locked --with skyfield==1.55 --with skyfield-data==7.0.0 \
    --with jplephem==2.24 --with numpy==2.5.5 python tests/fixtures/generate_solar_terms.py
"""

import csv
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import file_digest
from importlib.metadata import distribution

import numpy as np
from skyfield.api import load, load_file
from skyfield.framelib import ecliptic_frame

NAMES = "小寒 大寒 立春 雨水 惊蛰 春分 清明 谷雨 立夏 小满 芒种 夏至 小暑 大暑 立秋 处暑 白露 秋分 寒露 霜降 立冬 小雪 大雪 冬至".split()
BEIJING = timezone(timedelta(hours=8))
DE421_SHA256 = "a20a7139da04cbc462454634918e9a9ca69127044e2cc9d4f9c16e238d2deedc"


def crossings(year, eph, ts):
    start = datetime(year, 1, 1, tzinfo=BEIJING)
    targets = (285 + np.arange(24) * 15) % 360

    def reached(seconds):
        times = ts.from_datetimes([start + timedelta(seconds=int(s)) for s in seconds])
        sun = eph["earth"].at(times).observe(eph["sun"]).apparent()
        longitude = sun.frame_latlon(ecliptic_frame)[1].degrees
        return (longitude - targets + 180) % 360 - 180 >= 0

    # Each longitude increases through its target within this ten-day bracket.
    centers = ((4.5 + np.arange(24) * 365.2422 / 24) * 86400).astype(int)
    lo, hi = centers - 5 * 86400, centers + 5 * 86400
    if reached(lo).any() or not reached(hi).all():
        raise ValueError(f"Unbracketed solar term in {year}")
    while (hi - lo).max() > 1:
        mid = (lo + hi) // 2
        after = reached(mid)
        lo, hi = np.where(after, lo, mid), np.where(after, mid, hi)
    return [(start + timedelta(seconds=int(s))).strftime("%m-%dT%H:%M:%S") for s in hi]


def main():
    path = distribution("skyfield-data").locate_file("skyfield_data/data/de421.bsp")
    with path.open("rb") as binary:
        if file_digest(binary, "sha256").hexdigest() != DE421_SHA256:
            raise ValueError("Unexpected DE421 kernel")
    ts = load.timescale(builtin=True)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["year", *NAMES])
    with closing(load_file(str(path))) as eph:
        # Whole civil years shared by leap-second UTC and DE421.
        for year in range(1972, 2053):
            writer.writerow([year, *crossings(year, eph, ts)])


if __name__ == "__main__":
    main()
