import datetime
import warnings
from collections.abc import Sequence
from contextvars import ContextVar
from typing import Literal, Self

from tyme4py import eightchar, lunar, solar
from tyme4py.eightchar.provider import EightCharProvider
from typing_extensions import deprecated

from divicast.entities.pillars import FourPillars
from divicast.entities.trigram import Trigram
from divicast.time_utils import eight_char_provider, four_pillars_from_tyme, to_solar_time

from ..entities.daemon import Daemon
from ..entities.ganzhi import Canggan, Dizhi, Nayin, Shishen, SixtyJiazi, Tiangan, TwelveZhangsheng
from ..entities.misc import Gender
from .analysis import analyze_chart
from .analysis_models import ChartAnalysis
from .daemon import collect_shensha
from .details import NatalDetails, build_natal, life_stage
from .flow import TargetFlowDetails, calculate_flow
from .local_time import UTC8, TimeContext, resolve_local_time
from .luck import LuckSchedule, LuckTimeline
from .rules import BirthChartRules, DayHourBasis, LifeStageMethod, MingguaMethod, TaiyuanMethod
from .terms import CalendarTime, flow_year_number

_DEPRECATED = "Use BirthChart.from_normalized_time() or BirthChart.from_local_time()."
_legacy_factory = ContextVar("birth_chart_legacy_factory", default=False)


class ZhuInfo:
    """单柱的完整信息；根据干支、日主和已计算的神煞一次构造。"""

    _sixty_jiazi: SixtyJiazi
    zhuxing: Shishen  # 主星
    canggan: list[Canggan]  # 藏干
    fuxing: list[Shishen]  # 副星
    xingyun: TwelveZhangsheng  # 星运
    zizuo: TwelveZhangsheng  # 自坐
    shensha: list[Daemon]  # 神煞

    def __init__(
        self, sixty_jiazi: SixtyJiazi, *, day_master: Tiangan, shensha: Sequence[Daemon],
        stage_method: LifeStageMethod = LifeStageMethod.TEN_STEMS,
    ) -> None:
        if not isinstance(sixty_jiazi, SixtyJiazi):
            raise TypeError("sixty_jiazi must be a SixtyJiazi")
        if not isinstance(day_master, Tiangan):
            raise TypeError("day_master must be a Tiangan")
        if isinstance(shensha, (str, bytes, bytearray)) or not isinstance(shensha, Sequence):
            raise TypeError("shensha must be a sequence of Daemon values")
        shensha_values = list(shensha)
        if any(not isinstance(value, Daemon) for value in shensha_values):
            raise TypeError("shensha must contain only Daemon values")

        self._sixty_jiazi = sixty_jiazi
        self.canggan = self.zhi.canggan()
        self.zhuxing = day_master.get_shishen(self.gan)
        self.fuxing = [day_master.get_shishen(canggan.gan) for canggan in self.canggan]
        stage_method = LifeStageMethod(stage_method)
        self.xingyun = life_stage(day_master, self.zhi, stage_method)
        self.zizuo = life_stage(self.gan, self.zhi, stage_method)
        self.shensha = shensha_values

    @property
    def sixty_jiazi(self) -> SixtyJiazi:
        return self._sixty_jiazi

    @property
    def gan(self) -> Tiangan:
        return self.sixty_jiazi.gan

    @property
    def zhi(self) -> Dizhi:
        return self.sixty_jiazi.zhi

    @property
    def nayin(self) -> Nayin:
        return self.sixty_jiazi.get_nayin()

    @property
    def kongwang(self) -> tuple[Dizhi, Dizhi]:
        return self.sixty_jiazi.get_kongwang()


class BirthChart:
    # 原始信息
    _birth_solar: datetime.datetime  # 原显示时间：归一化钟面或带偏移的出生地民用时间
    _gender: Gender  # 性别

    # tyme4py库类型的辅助时间信息
    _bazi: eightchar.EightChar
    _solar_time: solar.SolarTime
    _luck: LuckSchedule
    _natal_cache: NatalDetails | None
    _luck_cache: LuckTimeline | None
    _calc_rules: dict[str, str]

    # 命盘里除了四柱之外的其他属性
    kongwang: tuple[Dizhi, Dizhi]  # 空亡
    chinese_zodiac: str  # 生肖
    sign: str  # 星座
    taiyuan: str  # 胎元
    shengong: str  # 身宫
    minggua: str  # 命卦
    minggong: str  # 命宫
    taixi: str  # 胎息
    term: solar.SolarTermDay  # 二十四节气

    # 四柱
    _pillars: FourPillars
    yearzhu: ZhuInfo
    monthzhu: ZhuInfo
    dayzhu: ZhuInfo
    bihourzhu: ZhuInfo

    # 客观属性外的一些启发式分析结果，供后续更复杂的分析与对照使用
    chart_analysis: ChartAnalysis

    @property
    def pillars(self) -> FourPillars:
        """命盘的基础四柱；各柱的命盘信息引用其中对应的干支值。"""
        return self._pillars

    @property
    def birth_datetime(self) -> datetime.datetime:
        return self._birth_solar

    @property
    def gender(self) -> Gender:
        return self._gender

    @property
    def natal(self) -> NatalDetails:
        """只查原局，无需指定目标时刻。"""
        if self._natal_cache is None:
            self._natal_cache = build_natal(self)
        return self._natal_cache

    @property
    def luck(self) -> LuckTimeline:
        """起运依据与按需查询的大运、童限和流年。"""
        if self._luck_cache is None:
            self._luck_cache = LuckTimeline._from_chart(self)
        return self._luck_cache

    def at(self, target_dt: CalendarTime) -> TargetFlowDetails:
        """归一化盘传同一钟面的无时区时间（包括儒略历闰日），出生地盘传带偏移的 datetime。"""
        return calculate_flow(self, target_dt)

    @classmethod
    def get_eightchar_provider(cls, calc_rules: dict[str, str] | None = None) -> EightCharProvider:
        """
        返回本次调用的八字计算器，规则主要区分晚子时的日柱归属。
        可选规则：
        - "default_next_day": 23:00-23:59 的日柱算次日。
        - "lunar_sect2_day_same": 23:00-23:59 的日柱算当天（八字默认）。
        时柱沿用对应 Tyme 算法，不表示时柱与日柱的天干相同。
        """
        rules = calc_rules or {}
        return eight_char_provider(rules.get("zi_hour", "lunar_sect2_day_same"))

    @classmethod
    def calc_eightchar(
        cls, lunar_hour: lunar.LunarHour, calc_rules: dict[str, str] | None = None
    ) -> eightchar.EightChar:
        """按本次调用指定口径计算八字，不依赖 tyme4py 的全局 provider。"""
        return cls.get_eightchar_provider(calc_rules).get_eight_char(lunar_hour)

    @deprecated(_DEPRECATED, category=None)
    def __init__(
        self, birth_solar: datetime.datetime, gender: Gender, calc_rules: dict[str, str] | None = None
    ) -> None:
        """构造包含完整盘面和分析结果的命盘；时间须由调用方归一化。"""
        if not _legacy_factory.get():
            warnings.warn(_DEPRECATED, DeprecationWarning, stacklevel=2)
        self._initialize(birth_solar, gender, calc_rules or {}, None, None)

    def _initialize(
        self, birth_solar: datetime.datetime, gender: Gender, calc_rules: dict[str, str],
        rules: BirthChartRules | None, context: TimeContext | None,
    ) -> None:
        self._birth_solar = birth_solar
        self._time_context = context
        self._rules = rules
        self._solar_time = self._calendar_time(birth_solar, context)
        if not isinstance(gender, Gender):
            raise TypeError("gender must be a Gender")
        self._gender = gender
        self._calc_rules = calc_rules
        self._bazi = self._eight_char_at(self._solar_time, context)
        self._pillars = four_pillars_from_tyme(self._bazi)
        self._luck = LuckSchedule.calculate(
            self._solar_time, self.pillars, gender, rules.luck_start_method if rules else None,
            microsecond=birth_solar.microsecond,
        )

        self.assemble()
        self.analyze()

    @classmethod
    @deprecated(_DEPRECATED)
    def create(cls, dt: datetime.datetime, gender: Gender, calc_rules: dict[str, str] | None = None) -> Self:
        """创建完整命盘，与直接调用构造函数等价。

        `dt` 必须是调用方已经归一化好的排盘时间，且必须是 naive datetime。
        """
        token = _legacy_factory.set(True)
        try:
            return cls(dt, gender, calc_rules=calc_rules)
        finally:
            _legacy_factory.reset(token)

    @property
    def rules(self) -> BirthChartRules | None:
        return self._rules

    @property
    def time_context(self) -> TimeContext | None:
        return self._time_context

    @classmethod
    def from_normalized_time(
        cls, dt: datetime.datetime, gender: Gender, *, rules: BirthChartRules | None = None,
    ) -> Self:
        """使用已经归一化的无时区钟面，逐盘选择换日和起运算法。"""
        return cls._from_time(dt, gender, rules, None)

    @classmethod
    def from_local_time(
        cls, local_dt: datetime.datetime, gender: Gender, *, timezone: str,
        day_hour_basis: DayHourBasis | Literal["civil", "apparent_solar"] = "civil", longitude: float | None = None,
        fold: Literal[0, 1] | None = None, rules: BirthChartRules | None = None,
    ) -> Self:
        """按出生瞬间判交节，按出生地民用时间或真太阳时定日、时柱。"""
        context = resolve_local_time(local_dt, timezone, day_hour_basis, longitude, fold)
        return cls._from_time(context.civil_datetime, gender, rules, context)

    @classmethod
    def _from_time(
        cls, dt: datetime.datetime, gender: Gender, rules: BirthChartRules | None, context: TimeContext | None,
    ) -> Self:
        if rules is None:
            rules = BirthChartRules()
        if not isinstance(rules, BirthChartRules):
            raise TypeError("rules must be a BirthChartRules instance")
        chart = cls.__new__(cls)
        chart._initialize(dt, gender, rules.as_calc_rules(), rules, context)
        return chart

    @staticmethod
    def _calendar_time(dt: datetime.datetime, context: TimeContext | None) -> solar.SolarTime:
        if context is not None:
            dt = context.instant_utc.astimezone(UTC8).replace(tzinfo=None)
        return to_solar_time(dt)

    def _eight_char_at(self, time: solar.SolarTime, context: TimeContext | None) -> eightchar.EightChar:
        calendar = self.calc_eightchar(time.get_lunar_hour(), self._calc_rules)
        if context is None:
            return calendar
        clock = to_solar_time(context.pillar_clock)
        if clock == time:
            return calendar
        local = self.calc_eightchar(clock.get_lunar_hour(), self._calc_rules)
        return eightchar.EightChar(calendar.get_year(), calendar.get_month(), local.get_day(), local.get_hour())

    def assemble(self) -> None:
        """装配盘面和各柱信息；构造过程会自动调用。"""
        self._natal_cache = None
        self._luck_cache = None
        rules = self.rules or BirthChartRules()
        shensha_by_pillar, self._shensha_hits = collect_shensha(self.pillars, self._gender, rules.tianyi, rules.sanqi)
        pillar_infos = [
            ZhuInfo(pillar, day_master=self.pillars.day.gan, shensha=shensha, stage_method=rules.life_stage)
            for pillar, shensha in zip(self.pillars, shensha_by_pillar, strict=True)
        ]
        self.yearzhu, self.monthzhu, self.dayzhu, self.bihourzhu = pillar_infos

        self.kongwang = self.dayzhu.sixty_jiazi.get_kongwang()
        self.chinese_zodiac = self.yearzhu.zhi.chinese_zodiac()
        solar_day = self._solar_time.get_solar_day()
        civil_day = solar_day
        if self.time_context is not None:
            civil = self.time_context.civil_datetime
            civil_day = solar.SolarDay.from_ymd(civil.year, civil.month, civil.day)
        self.sign = civil_day.get_constellation().get_name()
        term = self._solar_time.get_term()
        days_since_term = solar_day.subtract(term.get_solar_day())
        self.term = solar.SolarTermDay(term, days_since_term)

        if rules.taiyuan == TaiyuanMethod.BEFORE_300_DAYS:
            # 按历日回退，保留取节钟面。Tyme 1.5.1 的负秒位移在跨日时会截断。
            day = solar_day.next(-300)
            earlier = solar.SolarTime.from_ymd_hms(
                day.get_year(), day.get_month(), day.get_day(),
                self._solar_time.get_hour(), self._solar_time.get_minute(), self._solar_time.get_second(),
            )
            self.taiyuan = self.calc_eightchar(earlier.get_lunar_hour(), self._calc_rules).get_month().get_name()
        else:
            self.taiyuan = self._bazi.get_fetal_origin().get_name()
        self.taixi = self._bazi.get_fetal_breath().get_name()
        self.shengong = self._bazi.get_body_sign().get_name()
        self.minggua = self._calc_minggua()
        self.minggong = self._calc_minggong()

    def analyze(self) -> None:
        """计算并填充统一分析结果；构造过程会自动调用。"""
        self.chart_analysis = analyze_chart(self)

    def _calc_minggua(self) -> str:
        """默认按农历年，另可选立春年。下元甲子（1984）男起兑七、女起艮八。"""
        method = self._calc_rules.get("minggua", "bazhai")
        if self.rules is not None and method == MingguaMethod.BAZHAI_LICHUN:
            year = flow_year_number(self._solar_time)
        elif method == MingguaMethod.BAZHAI:
            year = self._solar_time.get_solar_day().get_lunar_day().get_year()
        else:
            return ""

        elapsed = year - 1984
        num = (7 - elapsed if self._gender == Gender.Male else 8 + elapsed) % 9 or 9
        if num == 5:
            num = 2 if self._gender == Gender.Male else 8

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
        return str(trigram_map[num])

    def _calc_minggong(self) -> str:
        """
        命宫（简化规则）:
        - 使用农历月与时支推算
        - 月支以寅为一月起点，时支以子为一时起点
        - 命宫序号 = 月序号 + 时序号 - 1（超出12则循环）
        """
        method = self._calc_rules.get("minggong", "eightchar_own_sign")
        if method == "eightchar_own_sign":
            return str(self._bazi.get_own_sign().get_name())
        if method != "month_hour_simple":
            return ""
        # LunarDay.get_month() 的负号表示闰月。简法按同名月取 1..12 的正月序。
        month = self._solar_time.get_solar_day().get_lunar_day().get_lunar_month().get_month()
        return str(Dizhi.Yin.next(month - 1 + self.bihourzhu.zhi.num))
