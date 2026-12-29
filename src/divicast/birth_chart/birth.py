"""按盘建模。出生原局、运程查询和标准报告共享同一组计算规则。"""

from __future__ import annotations

import datetime
from typing import Literal, Self

from tyme4py import eightchar, solar

from ..entities.ganzhi import Dizhi, SixtyJiazi
from ..entities.misc import Gender
from ..entities.pillars import FourPillars
from ..entities.trigram import Trigram
from ..time_utils import eight_char_provider, four_pillars_from_tyme, to_solar_time
from .analysis import analyze_chart
from .details import BirthInfo, NatalDetails, build_natal
from .flow import TargetFlowDetails, calculate_flow
from .local_time import TimeContext, resolve_local_time
from .luck import LuckTimeline
from .output import BirthChartReport, HeuristicAnalysis, build_report
from .relations import RelationScope
from .rules import BirthChartRules, DayHourBasis, DayRollover, MinggongMethod, MingguaMethod, TaiyuanMethod
from .terms import CalendarTime, flow_year_number


class BirthChart:
    """通过两个时间工厂建盘。查询时段和导出范围由调用者决定。"""

    _birth: BirthInfo
    _rules: BirthChartRules
    _solar_time: solar.SolarTime
    _bazi: eightchar.EightChar
    _pillars: FourPillars
    _natal_cache: NatalDetails | None = None
    _luck_cache: LuckTimeline | None = None
    _analysis_cache: HeuristicAnalysis | None = None

    def __init__(self) -> None:
        raise TypeError("Use BirthChart.from_normalized_time() or BirthChart.from_local_time()")

    @property
    def birth(self) -> BirthInfo:
        return self._birth

    @property
    def birth_datetime(self) -> datetime.datetime:
        return self.birth.at

    @property
    def gender(self) -> Gender:
        return self.birth.gender

    @property
    def time_context(self) -> TimeContext | None:
        return self.birth.time_context

    @property
    def rules(self) -> BirthChartRules:
        return self._rules

    @property
    def pillars(self) -> FourPillars:
        return self._pillars

    @property
    def natal(self) -> NatalDetails:
        if self._natal_cache is None:
            self._natal_cache = build_natal(self)
        return self._natal_cache

    @property
    def luck(self) -> LuckTimeline:
        if self._luck_cache is None:
            self._luck_cache = LuckTimeline._from_chart(self)
        return self._luck_cache

    @property
    def heuristic_analysis(self) -> HeuristicAnalysis:
        if self._analysis_cache is None:
            self._analysis_cache = HeuristicAnalysis.from_analysis(analyze_chart(self.natal.pillars))
        return self._analysis_cache

    def at(self, target_dt: CalendarTime) -> TargetFlowDetails:
        """归一化盘传无时区钟面，出生地盘传带偏移的瞬间。"""
        return calculate_flow(self, target_dt)

    def report(
        self,
        target_dt: CalendarTime | None = None,
        *,
        cycle_count: int | None = None,
        flow_year: int | None = None,
        relations_through: RelationScope | None = None,
        include_cycle_relations: bool = False,
        include_month_relations: bool = False,
        include_analysis: bool = False,
    ) -> BirthChartReport:
        """默认导出出生信息、规则和原局。时点、大运表、整年和评分可独立请求。"""
        return build_report(
            self,
            target_dt,
            cycle_count,
            flow_year,
            relations_through,
            include_cycle_relations=include_cycle_relations,
            include_month_relations=include_month_relations,
            include_analysis=include_analysis,
        )

    @classmethod
    def from_normalized_time(
        cls,
        dt: datetime.datetime,
        gender: Gender,
        *,
        rules: BirthChartRules | None = None,
    ) -> Self:
        """使用已经归一化的无时区钟面，逐盘选择换日和起运算法。"""
        return cls._from_time(dt, gender, rules, None)

    @classmethod
    def from_local_time(
        cls,
        local_dt: datetime.datetime,
        gender: Gender,
        *,
        timezone: str,
        day_hour_basis: DayHourBasis | Literal["civil", "apparent_solar"] = "civil",
        longitude: float | None = None,
        fold: Literal[0, 1] | None = None,
        rules: BirthChartRules | None = None,
    ) -> Self:
        """按出生瞬间判交节，按出生地民用时间或真太阳时定日、时柱。"""
        context = resolve_local_time(local_dt, timezone, day_hour_basis, longitude, fold)
        return cls._from_time(context.civil_datetime, gender, rules, context)

    @classmethod
    def _from_time(
        cls,
        dt: datetime.datetime,
        gender: Gender,
        rules: BirthChartRules | None,
        context: TimeContext | None,
    ) -> Self:
        if rules is None:
            rules = BirthChartRules()
        if not isinstance(rules, BirthChartRules):
            raise TypeError("rules must be a BirthChartRules instance")
        if not isinstance(gender, Gender):
            raise TypeError("gender must be a Gender")
        chart = cls.__new__(cls)
        chart._rules = rules
        instant = chart._calendar_time(dt, context)
        chart._solar_time = instant
        chart._bazi = chart._eight_char_at(instant, context)
        chart._pillars = four_pillars_from_tyme(chart._bazi)
        solar_day = instant.get_solar_day()
        civil_day = solar.SolarDay.from_ymd(dt.year, dt.month, dt.day) if context else solar_day
        chart._birth = BirthInfo(
            at=dt,
            gender=gender,
            time_mode="local" if context else "normalized",
            time_context=context,
            lunar_date=str(instant.get_lunar_hour()),
            zodiac=chart.pillars.year.zhi.chinese_zodiac(),
            constellation=civil_day.get_constellation().get_name(),
            term_day=1 + solar_day.subtract(instant.get_term().get_solar_day()),
        )
        return chart

    @staticmethod
    def _calendar_time(dt: datetime.datetime, context: TimeContext | None) -> solar.SolarTime:
        return to_solar_time(context.calendar_at.replace(tzinfo=None) if context else dt)

    def _eight_char_at(self, time: solar.SolarTime, context: TimeContext | None) -> eightchar.EightChar:
        method = "default_next_day" if self.rules.day_rollover == DayRollover.ZI_HOUR else "lunar_sect2_day_same"
        provider = eight_char_provider(method)
        calendar = provider.get_eight_char(time.get_lunar_hour())
        if context is None:
            return calendar
        clock = to_solar_time(context.pillar_clock)
        if clock == time:
            return calendar
        local = provider.get_eight_char(clock.get_lunar_hour())
        return eightchar.EightChar(calendar.get_year(), calendar.get_month(), local.get_day(), local.get_hour())

    def _calc_taiyuan(self) -> SixtyJiazi:
        if self.rules.taiyuan == TaiyuanMethod.BEFORE_300_DAYS:
            # 按历日回退，保留取节钟面。Tyme 1.5.1 的负秒位移在跨日时会截断。
            day = self._solar_time.get_solar_day().next(-300)
            earlier = solar.SolarTime.from_ymd_hms(
                day.get_year(),
                day.get_month(),
                day.get_day(),
                self._solar_time.get_hour(),
                self._solar_time.get_minute(),
                self._solar_time.get_second(),
            )
            return SixtyJiazi.parse(self._eight_char_at(earlier, None).get_month().get_name())
        return SixtyJiazi.parse(self._bazi.get_fetal_origin().get_name())

    def _calc_minggua(self) -> Trigram | None:
        """默认按农历年，另可选立春年。下元甲子（1984）男起兑七、女起艮八。"""
        method = self.rules.minggua
        if method == MingguaMethod.BAZHAI_LICHUN:
            year = flow_year_number(self._solar_time)
        elif method == MingguaMethod.BAZHAI:
            year = self._solar_time.get_solar_day().get_lunar_day().get_year()
        else:
            return None

        elapsed = year - 1984
        num = (7 - elapsed if self.gender == Gender.Male else 8 + elapsed) % 9 or 9
        if num == 5:
            num = 2 if self.gender == Gender.Male else 8

        trigram_map = {
            1: Trigram.Kan,
            2: Trigram.Kun,
            3: Trigram.Zhen,
            4: Trigram.Xun,
            6: Trigram.Qian,
            7: Trigram.Dui,
            8: Trigram.Gen,
            9: Trigram.Li,
        }
        return trigram_map[num]

    def _calc_minggong(self) -> SixtyJiazi | Dizhi | None:
        if self.rules.minggong is None:
            return None
        if self.rules.minggong == MinggongMethod.EIGHTCHAR_OWN_SIGN:
            return SixtyJiazi.parse(self._bazi.get_own_sign().get_name())
        # 简化命宫按同名月取序，闰月和普通月共用 1..12。
        month = self._solar_time.get_solar_day().get_lunar_day().get_lunar_month().get_month()
        return Dizhi.Yin.next(month - 1 + self.pillars.hour.zhi.num)
