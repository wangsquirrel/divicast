"""Optional audit, not part of unit tests. Compare Tyme cutovers to DE421.

Run from the project root:
    uv run --locked --with skyfield==1.55 --with skyfield-data==7.0.0 \
        --with jplephem==2.24 --with numpy==2.5.5 \
        python tests/fixtures/check_sixline_jie_seconds.py
"""

import argparse
import csv
import json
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


def reference_times(bazi):
    with (HERE / "sixline_calendar_2026.csv").open(encoding="utf-8") as data:
        rows = list(csv.DictReader(data))
    angles = {row["term"]: (285 + i * 15) % 360 for i, row in enumerate(rows)}
    if bazi:
        # Recover the original whole-second boundaries from the external bazi-mcp samples.
        samples = json.loads((HERE / "bazi_mcp_goldens.json").read_text(encoding="utf-8"))["samples"]
        for sample in samples:
            name = sample["id"]
            if name.endswith("_plus0s") or name.startswith("term_") and name.endswith("_pre"):
                instant = datetime.fromisoformat(sample["solar_datetime"]).replace(tzinfo=BEIJING)
                term = "立春" if name.endswith("_plus0s") else name.split("_")[1]
                if name.endswith("_pre"):
                    instant += timedelta(seconds=1)
                yield term, angles[term], instant, instant
    else:
        for row in rows:
            if row["tyme_1_3_4_utc08"]:
                yield (row["term"], angles[row["term"]],
                       datetime.fromisoformat(row["official_utc08"]).replace(tzinfo=BEIJING),
                       datetime.fromisoformat(row["tyme_1_3_4_utc08"]).replace(tzinfo=BEIJING))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bazi", action="store_true", help="audit the boundaries used in the bazi-mcp goldens")
    args = parser.parse_args()
    path = distribution("skyfield-data").locate_file("skyfield_data/data/de421.bsp")
    with path.open("rb") as binary:
        if file_digest(binary, "sha256").hexdigest() != DE421_SHA256:
            raise ValueError("Unexpected DE421 kernel")
    # No Earth rotation orientation data: geocentric, not topocentric.
    ts = load.timescale(builtin=True)
    with closing(load_file(str(path))) as eph:
        print("term,tyme_utc08,de421_utc08,de421_minus_tyme_seconds")
        for term, target, center, tyme in reference_times(args.bazi):

            def offset(seconds):
                t = ts.from_datetime(center + timedelta(seconds=seconds))
                lon = eph["earth"].at(t).observe(eph["sun"]).apparent().frame_latlon(ecliptic_frame)[1].degrees
                return (lon - target + 180) % 360 - 180

            lo, hi = -180.0, 180.0
            if not offset(lo) < 0 < offset(hi):
                raise ValueError(f"Root not bracketed: {term}")
            while hi - lo > 0.01:
                mid = (lo + hi) / 2
                if offset(mid) < 0:
                    lo = mid
                else:
                    hi = mid
            calculated = center + timedelta(seconds=(lo + hi) / 2)
            delta = (calculated - tyme).total_seconds()
            print(f"{term},{tyme.isoformat()},{calculated.isoformat(timespec='milliseconds')},{delta:.1f}")


if __name__ == "__main__":
    main()
