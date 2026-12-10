"""Per-chart start-of-luck calculation and the civil-year labels used by fortune tables."""

from dataclasses import dataclass
from typing import Literal

from tyme4py.eightchar import ChildLimit, ChildLimitInfo, EightChar
from tyme4py.eightchar.provider.impl import DefaultChildLimitProvider, LunarSect1ChildLimitProvider
from tyme4py.solar import SolarTerm, SolarTime

from divicast.entities.misc import Gender
from divicast.entities.pillars import FourPillars

LuckStartMethod = Literal["tyme_seconds", "traditional_double_hours"]


@dataclass(frozen=True, slots=True)
class LuckSchedule:
    eight_char: EightChar
    forward: bool
    timing: ChildLimitInfo | ChildLimit
    selected_jie: SolarTerm | None

    @classmethod
    def calculate(
        cls, birth: SolarTime, eight_char: EightChar, pillars: FourPillars, gender: Gender, method: LuckStartMethod,
    ) -> "LuckSchedule":
        forward = gender.yinyang == pillars.year.gan.yinyang
        jie = birth.get_term()
        if not jie.is_jie():
            jie = jie.next(-1)
        if forward:
            jie = jie.next(2)
        provider = DefaultChildLimitProvider() if method == "tyme_seconds" else LunarSect1ChildLimitProvider()
        return cls(eight_char, forward, provider.get_info(birth, jie), jie)

    @property
    def start_year(self) -> int:
        return self.timing.get_end_time().get_year()

    def age_in(self, year: int) -> int:
        return year - self.timing.get_start_time().get_year() + 1

    def major_pillar(self, decade_index: int) -> str:
        step = decade_index + 1
        return self.eight_char.get_month().next(step if self.forward else -step).get_name()

    def minor_pillar(self, year: int) -> str:
        age = self.age_in(year)
        return self.eight_char.get_hour().next(age if self.forward else -age).get_name()
