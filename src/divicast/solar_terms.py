"""Solar-term cutovers on the UTC+08:00 civil clock used for chart input."""

import csv
from bisect import bisect_right
from datetime import datetime
from functools import cache
from importlib.resources import files
from typing import Literal, Self

from tyme4py import solar
from tyme4py.jd import JulianDay

SolarTermsSource = Literal["tyme_UTC+08:00", "de421_UTC+08:00"]


@cache
def _de421_terms() -> dict[int, tuple[datetime, ...]]:
    with files("divicast").joinpath("solar_terms_de421.csv").open(encoding="utf-8", newline="") as source:
        rows = csv.reader(source)
        next(rows)
        return {
            int(year): tuple(datetime.fromisoformat(f"{year}-{stamp}") for stamp in stamps)
            for year, *stamps in rows
        }


def solar_terms_source(year: int) -> SolarTermsSource:
    return "de421_UTC+08:00" if year in _de421_terms() else "tyme_UTC+08:00"


def civil_datetime(time: solar.SolarTime) -> datetime:
    return datetime(
        time.get_year(), time.get_month(), time.get_day(), time.get_hour(), time.get_minute(), time.get_second()
    )


def calibrated_term_index(time: solar.SolarTime) -> int | None:
    terms = _de421_terms().get(time.get_year())
    if terms is None:
        return None
    # Tyme index 0 is the previous December solstice, 1 is 小寒, 3 is 立春.
    return bisect_right(terms, civil_datetime(time))


class ChartSolarTerm(solar.SolarTerm):
    """A Tyme term that also gives downstream calculations the calibrated instant."""

    @classmethod
    def at(cls, time: solar.SolarTime) -> Self:
        index = calibrated_term_index(time)
        if index is None:
            term = time.get_term()
            return cls(term.get_year(), term.get_index())
        return cls(time.get_year(), index)

    def next(self, n: int) -> Self:
        return type(self)(self.get_year(), self.get_index() + n)

    def get_julian_day(self) -> JulianDay:
        index = self.get_index()
        civil_year = self.get_year() - (index == 0)
        terms = _de421_terms().get(civil_year)
        if terms is None:
            return super().get_julian_day()
        instant = terms[index - 1]  # index 0 is the last term of the civil year.
        return JulianDay.from_ymd_hms(
            instant.year, instant.month, instant.day, instant.hour, instant.minute, instant.second
        )
