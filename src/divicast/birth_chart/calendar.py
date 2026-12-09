"""Second-precision year/month selection for the natal chart.

Tyme's civil-day term lookup can assign a term to a different calendar date
from its precise instant. Select by the latter, without changing the ephemeris.
"""
from functools import lru_cache

from tyme4py.solar import SolarTerm, SolarTime


def _clock(value: SolarTime) -> tuple[int, int, int, int, int, int]:
    return (
        value.get_year(), value.get_month(), value.get_day(),
        value.get_hour(), value.get_minute(), value.get_second(),
    )


@lru_cache(maxsize=256)
def _term_cutovers(year: int, month: int) -> tuple[tuple[tuple[int, ...], int, int], ...]:
    # Tyme's index 0 is the winter solstice of the preceding Gregorian year.
    # The first term in January is index 1 (小寒); in December it is 23 (大雪).
    # Include both adjacent months so a term may lie on either side of midnight
    # or of the civil-month boundary. Cache only immutable coordinates.
    result = []
    for index in range(2 * month - 3, 2 * month + 3):
        term = SolarTerm.from_index(year, index)
        result.append((_clock(term.get_julian_day().get_solar_time()), term.get_year(), term.get_index()))
    return tuple(result)


def term_coordinates_at(value: SolarTime) -> tuple[int, int]:
    now = _clock(value)
    for instant, year, index in reversed(_term_cutovers(now[0], now[1])):
        if instant <= now:
            return year, index
    raise ValueError(f"No earlier solar term for {value}")


def term_at(value: SolarTime) -> SolarTerm:
    return SolarTerm.from_index(*term_coordinates_at(value))
