"""起卦、确定历法依据，再按同一套纳甲规则装盘。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property, lru_cache
from inspect import getattr_static
from itertools import combinations
from typing import Self

from pydantic import model_validator
from typing_extensions import deprecated

from ..entities.daemon import Daemon
from ..entities.ganzhi import Dizhi, SixtyJiazi, Tiangan
from ..entities.liushen import Liushen
from ..entities.pillars import FourPillars
from ..entities.relative import Relative
from ..entities.trigram import Hexagram, Line, Trigram
from ..entities.wuxing import Wuxing
from ..local_time import UTC8, TimeContext
from ..time_utils import (
    CalendarConvention,
    TimeBasis,
    check_naive_datetime,
    create_four_pillars,
    create_kongwang,
)
from .calendar import CastTime, MonthDay, SolarMonth, solar_month
from .casting import (
    CastingInput,
    CastingRecord,
    CoinSide,
    GregorianTime,
    HexagramCast,
    MeihuaTime,
    NumberCast,
    YarrowCast,
    _position,
    draw_yarrow,
    hexagram_from_bits,
    meihua_time,
    normalize_casting,
    parse_hexagram,
    values_from_hexagram,
)
from .details import (
    HexagramDetails,
    LineChange,
    LineInHexagram,
    LinePosition,
    assemble_lines,
    describe,
)
from .relations import (
    BranchPoint,
    ChartRelations,
    LinePair,
    TrigramChange,
    YongshenRelations,
    branch_groups,
    branch_relation,
)
from .report import SixLineReport, build_report
from .rules import SixLineRules, resolve_rules
from .stars import Shensha, locate_stars

__all__ = ["DivinatorySymbol"]


@lru_cache(maxsize=4096)
def _hexagrams(values: tuple[int, ...]) -> tuple[HexagramDetails, HexagramDetails]:
    # 标准爻值已经校验。七、九为阳，六、九发动，故之卦六、七为阳。
    origin = hexagram_from_bits(sum(1 << i for i, v in enumerate(values) if v in (7, 9)))
    variant = hexagram_from_bits(sum(1 << i for i, v in enumerate(values) if v in (6, 7)))
    palace = origin.belongs_to_trigram()
    return describe(origin, palace), describe(variant, palace)


@dataclass(frozen=True)
class _ChartData:
    """仅供工厂一次性装入同一次计算的原始输入和派生结果。"""

    cast_at: datetime | None
    time_context: TimeContext | None
    bazi: FourPillars | None
    month_day: MonthDay
    calendar: CalendarConvention | None
    rules: SixLineRules
    casting: CastingRecord
    meihua: MeihuaTime | None
    origin: HexagramDetails
    variant: HexagramDetails
    lines: tuple[LinePosition, ...]
    kongwang: tuple[Dizhi, Dizhi]


@dataclass(frozen=True, init=False)
class DivinatorySymbol(_ChartData):
    """六爻盘。所有爻位以初爻为 1、上爻为 6。月日古例不补造其他柱和时间。"""

    def __init__(self) -> None:
        raise TypeError("Use a DivinatorySymbol factory such as from_line_values()")

    def report(self, *, yongshen: Wuxing | LineInHexagram | LinePosition | BranchPoint | None = None) -> SixLineReport:
        """组合标准报告。只在调用者明确给出用神时附加相关五行和命中位置。"""
        return build_report(self, yongshen)

    @model_validator(mode="before")
    @classmethod
    def _require_chart(cls, value: object) -> object:
        if not isinstance(value, cls):
            raise ValueError("Use a DivinatorySymbol factory such as from_line_values()")  # noqa: TRY004 - Pydantic validation
        return value

    @classmethod
    def cast_random(
        cls,
        *,
        now: CastTime | None = None,
        bazi: FourPillars | None = None,
        month_day: MonthDay | None = None,
        rules: SixLineRules | None = None,
        calc_rules: Mapping[str, str] | None = None,
    ) -> Self:
        """从初爻到上爻各模拟一次三枚公平硬币。"""
        return cls._create(now=now, bazi=bazi, month_day=month_day, rules=rules, calc_rules=calc_rules)

    @classmethod
    def cast_yarrow(
        cls,
        *,
        now: CastTime | None = None,
        bazi: FourPillars | None = None,
        month_day: MonthDay | None = None,
        rules: SixLineRules | None = None,
    ) -> Self:
        """蓍草概率模拟，每爻独立三变。"""
        return cls._create(now=now, bazi=bazi, month_day=month_day, rules=rules, yarrow=True)

    @classmethod
    def from_gregorian_time(cls, now: CastTime, *, rules: SixLineRules | None = None) -> Self:
        """公历数字法，以年月日时取上卦，再加分钟取下卦和动位。"""
        source = GregorianTime(now.civil_datetime if isinstance(now, TimeContext) else check_naive_datetime(now))
        return cls._create(now=now, rules=rules, source=source, line_values=source.line_values)

    @classmethod
    def from_line_values(
        cls,
        line_values: Sequence[int],
        *,
        now: CastTime | None = None,
        bazi: FourPillars | None = None,
        month_day: MonthDay | None = None,
        rules: SixLineRules | None = None,
        calc_rules: Mapping[str, str] | None = None,
    ) -> Self:
        """手动输入标准爻值 6、7、8、9，初爻在前。"""
        if line_values is None:
            raise ValueError("from_line_values requires six line values in 6..9")
        return cls._create(
            line_values=line_values, now=now, bazi=bazi, month_day=month_day, rules=rules, calc_rules=calc_rules
        )

    @classmethod
    def from_coin_counts(
        cls,
        coin_counts: Sequence[int],
        *,
        coin_side: CoinSide,
        now: CastTime | None = None,
        bazi: FourPillars | None = None,
        month_day: MonthDay | None = None,
        rules: SixLineRules | None = None,
        calc_rules: Mapping[str, str] | None = None,
    ) -> Self:
        """传统铜钱计数。text 为字面、back 为背面。"""
        if coin_counts is None:
            raise ValueError("from_coin_counts requires six coin counts in 0..3")
        return cls._create(
            coin_counts=coin_counts,
            coin_side=coin_side,
            now=now,
            bazi=bazi,
            month_day=month_day,
            rules=rules,
            calc_rules=calc_rules,
        )

    @classmethod
    def from_hexagram(
        cls,
        origin: Hexagram | str,
        *,
        moving_lines: Sequence[int] = (),
        now: CastTime | None = None,
        bazi: FourPillars | None = None,
        month_day: MonthDay | None = None,
        rules: SixLineRules | None = None,
        calc_rules: Mapping[str, str] | None = None,
    ) -> Self:
        """本卦与明动爻位。省略 moving_lines 即静卦。"""
        h = parse_hexagram(origin)
        values = values_from_hexagram(h, moving_lines)
        positions = tuple(i for i, v in enumerate(values, 1) if v in (6, 9))
        return cls._create(
            line_values=values,
            source=HexagramCast("hexagram", h, positions, None),
            now=now,
            bazi=bazi,
            month_day=month_day,
            rules=rules,
            calc_rules=calc_rules,
        )

    @classmethod
    def from_hexagrams(
        cls,
        origin: Hexagram | str,
        variant: Hexagram | str,
        *,
        now: CastTime | None = None,
        bazi: FourPillars | None = None,
        month_day: MonthDay | None = None,
        rules: SixLineRules | None = None,
        calc_rules: Mapping[str, str] | None = None,
    ) -> Self:
        """从本卦和之卦逐位还原标准爻值。"""
        a, b = parse_hexagram(origin), parse_hexagram(variant)
        changed = tuple(i + 1 for i in range(6) if (a.num ^ b.num) & (1 << i))
        return cls._create(
            line_values=values_from_hexagram(a, changed),
            source=HexagramCast("hexagrams", a, changed, b),
            now=now,
            bazi=bazi,
            month_day=month_day,
            rules=rules,
            calc_rules=calc_rules,
        )

    @classmethod
    def from_numbers(
        cls,
        upper: int,
        lower: int,
        *,
        moving_number: int | None = None,
        add_hour: bool = False,
        now: CastTime | None = None,
        bazi: FourPillars | None = None,
        month_day: MonthDay | None = None,
        rules: SixLineRules | None = None,
        calc_rules: Mapping[str, str] | None = None,
    ) -> Self:
        """报数。上下各除八，动位按两数和、两数和加时支序或独立第三数除六。"""
        if type(add_hour) is not bool:
            raise TypeError("add_hour must be a bool")
        if add_hour and moving_number is not None:
            raise ValueError("choose either a third number or adding the hour")
        numbers = NumberCast(upper, lower, moving_number, None)
        return cls._create(
            source=numbers,
            add_hour=add_hour,
            now=now,
            bazi=bazi,
            month_day=month_day,
            rules=rules,
            calc_rules=calc_rules,
        )

    @classmethod
    def from_meihua_time(
        cls,
        now: CastTime,
        *,
        rules: SixLineRules | None = None,
        calc_rules: Mapping[str, str] | None = None,
    ) -> Self:
        """按东八区农历年月日和时支起卦。选择换日法只作用于装盘四柱。"""
        clock = now.calendar_at.replace(tzinfo=None) if isinstance(now, TimeContext) else now
        inputs = meihua_time(clock)
        values = inputs.line_values
        if getattr_static(cls, "create") is not getattr_static(DivinatorySymbol, "create"):
            # 历史子类可覆写 create 来附加记录，保留其调用参数和实例。
            if rules is None:
                chart = cls.create(line_values=values, now=now, calc_rules=calc_rules)
            else:
                chart = cls.create(line_values=values, now=now, calc_rules=calc_rules, rules=rules)
            if chart.line_values != values:
                raise ValueError("create override changed meihua line values")
            object.__setattr__(chart, "casting", CastingInput(input_format="meihua_time", values=values))
            object.__setattr__(chart, "meihua", inputs)
            return chart
        return cls._create(now=now, rules=rules, calc_rules=calc_rules, line_values=values, meihua=inputs)

    @classmethod
    @deprecated(
        "DivinatorySymbol.create() is deprecated. Use cast_random(), from_line_values(), or from_coin_counts()."
    )
    def create(
        cls,
        cnts: Sequence[int] | None = None,
        now: CastTime | None = None,
        bazi: FourPillars | None = None,
        *,
        line_values: Sequence[int] | None = None,
        coin_counts: Sequence[int] | None = None,
        coin_side: CoinSide | None = None,
        calc_rules: Mapping[str, str] | None = None,
        rules: SixLineRules | None = None,
    ) -> Self:
        """旧版 cnts 是 0–3 编码，不代表字面数。"""
        return cls._create(
            cnts=cnts,
            now=now,
            bazi=bazi,
            line_values=line_values,
            coin_counts=coin_counts,
            coin_side=coin_side,
            calc_rules=calc_rules,
            rules=rules,
        )

    @classmethod
    def _create(
        cls,
        *,
        now: CastTime | None = None,
        bazi: FourPillars | None = None,
        month_day: MonthDay | None = None,
        rules: SixLineRules | None = None,
        calc_rules: Mapping[str, str] | None = None,
        cnts: Sequence[int] | None = None,
        line_values: Sequence[int] | None = None,
        coin_counts: Sequence[int] | None = None,
        coin_side: CoinSide | None = None,
        source: NumberCast | HexagramCast | GregorianTime | YarrowCast | None = None,
        yarrow: bool = False,
        add_hour: bool = False,
        meihua: MeihuaTime | None = None,
    ) -> Self:
        rule = resolve_rules(rules, calc_rules)
        if bazi is not None and not isinstance(bazi, FourPillars):
            raise TypeError("bazi must be a FourPillars")
        if (bazi is not None or month_day is not None) and calc_rules is not None:
            raise ValueError("supplied pillars or month_day cannot be combined with calc_rules")
        context = now if isinstance(now, TimeContext) else None
        at = None
        calendar = None
        if month_day is not None:
            if not isinstance(month_day, MonthDay):
                raise TypeError("month_day must be a MonthDay")
            if bazi is not None or now is not None:
                raise ValueError("month_day is mutually exclusive with bazi and now")
        else:
            basis: TimeBasis = "caller_normalized_naive"
            if isinstance(now, TimeContext):
                if bazi is not None:
                    raise ValueError("local time and provided pillars are mutually exclusive")
                at = now.civil_datetime
                bazi = create_four_pillars(
                    now.calendar_at.replace(tzinfo=None),
                    calc_rules={"zi_hour": rule.zi_hour},
                    pillar_clock=now.pillar_clock,
                )
            else:
                if now is None:
                    at = datetime.now(UTC8).replace(tzinfo=None)
                    basis = "system_clock_utc8"
                else:
                    at = check_naive_datetime(now)
                if bazi is None:
                    bazi = create_four_pillars(at, calc_rules={"zi_hour": rule.zi_hour})
                    calendar = CalendarConvention.from_rules({"zi_hour": rule.zi_hour}, time_basis=basis)
                else:
                    calendar = CalendarConvention.for_provided_pillars(time_basis=basis)
            month_day = MonthDay(bazi.month.zhi, bazi.day)

        if yarrow:
            source = draw_yarrow()
            line_values = source.line_values
        if isinstance(source, NumberCast):
            if add_hour:
                if bazi is None:
                    raise ValueError("adding the hour requires a time or four pillars")
                source = NumberCast(source.upper_number, source.lower_number, None, bazi.hour.zhi)
            line_values = source.line_values
        codes, record = normalize_casting(cnts, line_values=line_values, coin_counts=coin_counts, coin_side=coin_side)
        values = tuple(x + 6 for x in codes)
        if meihua is not None:
            record = CastingInput(input_format="meihua_time", values=values)
        origin, variant = _hexagrams(values)
        void = create_kongwang(month_day.day)
        rows = assemble_lines(values, origin, variant, month_day.day, month_day.month_branch, void, rule.earth_growth)
        chart = cls.__new__(cls)
        _ChartData.__init__(
            chart, at, context, bazi, month_day, calendar, rule, source or record, meihua, origin, variant, rows, void
        )
        return chart

    @property
    def day(self) -> SixtyJiazi:
        return self.month_day.day

    @property
    def month_branch(self) -> Dizhi:
        return self.month_day.month_branch

    @property
    def day_branch(self) -> Dizhi:
        return self.day.zhi

    @property
    def xun_start(self) -> SixtyJiazi:
        return SixtyJiazi(Tiangan.Jia, self.day.zhi.next(-self.day.gan.num))

    @cached_property
    def solar_month(self) -> SolarMonth | None:
        if self.time_context is not None:
            return solar_month(self.time_context.calendar_at.replace(tzinfo=None), local=True)
        if self.cast_at is None or self.calendar is None or self.calendar.pillar_source == "provided":
            return None
        return solar_month(self.cast_at, local=False)

    @property
    def line_values(self) -> tuple[int, ...]:
        return tuple(line.value for line in self.lines)

    @property
    def _cnts(self) -> tuple[int, ...]:
        return tuple(line.value - 6 for line in self.lines)

    @property
    def origin_hexagram(self) -> Hexagram:
        return self.origin.hexagram

    @property
    def variant_hexagram(self) -> Hexagram:
        return self.variant.hexagram

    @property
    def origin_inside_trigram(self) -> Trigram:
        return self.origin.lower

    @property
    def origin_outside_trigram(self) -> Trigram:
        return self.origin.upper

    @property
    def variant_inside_trigram(self) -> Trigram:
        return self.variant.lower

    @property
    def variant_outside_trigram(self) -> Trigram:
        return self.variant.upper

    @property
    def six_denties(self) -> list[Liushen]:
        return [line.liushen for line in self.lines]

    def line(self, position: int) -> LinePosition:
        """按传统爻位取值。line(1) 为初爻，等同于 lines[0]。"""
        return self.lines[_position(position) - 1]

    @cached_property
    def subject(self) -> LinePosition:
        return next(line for line in self.lines if line.origin.is_subject)

    @cached_property
    def object(self) -> LinePosition:
        return next(line for line in self.lines if line.origin.is_object)

    @property
    def intervening_lines(self) -> tuple[LinePosition, ...]:
        low, high = sorted((self.subject.position, self.object.position))
        return self.lines[low : high - 1]

    @property
    def moving_lines(self) -> tuple[LinePosition, ...]:
        return tuple(line for line in self.lines if line.is_changed)

    @property
    def moving_positions(self) -> tuple[int, ...]:
        return tuple(line.position for line in self.moving_lines)

    @cached_property
    def changes(self) -> tuple[LineChange, ...]:
        return tuple(line.change for line in self.lines if line.change is not None)

    @property
    def moving_count(self) -> int:
        return len(self.changes)

    @property
    def is_static(self) -> bool:
        return not self.changes

    @property
    def is_all_moving(self) -> bool:
        return len(self.changes) == 6

    @property
    def only_moving(self) -> LinePosition | None:
        return self.moving_lines[0] if len(self.changes) == 1 else None

    @property
    def only_static(self) -> LinePosition | None:
        return next(line for line in self.lines if not line.is_changed) if len(self.changes) == 5 else None

    @property
    def missing_relatives(self) -> tuple[Relative, ...]:
        present = {line.origin.relative for line in self.lines}
        return tuple(r for r in Relative if r not in present)

    @property
    def transformed_missing_relatives(self) -> tuple[Relative, ...]:
        transformed = {change.transformed.relative for change in self.changes}
        return tuple(r for r in self.missing_relatives if r in transformed)

    @property
    def guashen(self) -> Dizhi:
        start = Dizhi.Zi if self.subject.origin.line == Line.YangYao else Dizhi.Wu
        return start.next(self.subject.position - 1)

    @property
    def shi_body_position(self) -> int:
        """世身按持世地支取位，与月卦身分别计算。"""
        return self.subject.origin.zhi.num % 6 + 1

    @property
    def chuangzhang(self) -> list[Dizhi]:
        return self.guashen.generate()

    @property
    def xianggui(self) -> list[Dizhi]:
        return self.guashen.restrain()

    def _positions(self, branches: Sequence[Dizhi]) -> tuple[int, ...]:
        return tuple(line.position for line in self.lines if line.origin.zhi in branches)

    @property
    def guashen_positions(self) -> tuple[int, ...]:
        return self._positions((self.guashen,))

    @property
    def chuangzhang_positions(self) -> tuple[int, ...]:
        return self._positions(self.chuangzhang)

    @property
    def xianggui_positions(self) -> tuple[int, ...]:
        return self._positions(self.xianggui)

    @cached_property
    def _actual_lines(self) -> tuple[LineInHexagram, ...]:
        return tuple(
            item
            for line in self.lines
            for item in (line.origin, line.transformed, line.origin.fushen)
            if item is not None
        )

    @cached_property
    def _points(self) -> tuple[BranchPoint, ...]:
        return tuple(item.point for item in self._actual_lines)

    def resolve_line(self, hit: BranchPoint) -> LineInHexagram:
        """从本盘命中位置取回本爻、实际化爻或伏神，避免按位置误取本爻。"""
        if not isinstance(hit, BranchPoint):
            raise TypeError("expected a BranchPoint from this chart")
        for line in self._actual_lines:
            if line.point is hit:
                return line
        raise ValueError("expected an original, transformed or hidden line hit from this chart")

    def matching_lines(self, *branches: Dizhi) -> tuple[BranchPoint, ...]:
        """按地支列出全部本爻、实际化爻和伏神。相同支在不同位置分别保留。"""
        if not branches or any(not isinstance(b, Dizhi) for b in branches):
            raise ValueError("provide one or more Dizhi values")
        return tuple(point for point in self._points if point.branch in branches)

    @cached_property
    def shensha(self) -> tuple[Shensha, ...]:
        return locate_stars(self.day, self.month_branch, self.rules, self._points)

    @property
    def daemons(self) -> dict[Daemon, list[Dizhi]]:
        return {s.star: list(s.branches) for s in self.shensha}

    @cached_property
    def relations(self) -> ChartRelations:
        pairs = tuple(
            LinePair(
                a.origin.point, b.origin.point, branch_relation(a.origin.zhi, b.origin.zhi, self.rules.earth_growth)
            )
            for a, b in combinations(self.lines, 2)
        )
        return ChartRelations(
            pairs,
            branch_groups(self.lines, self.month_branch, self.day_branch),
            TrigramChange(self.origin.lower, self.variant.lower),
            TrigramChange(self.origin.upper, self.variant.upper),
        )

    def for_yongshen(self, use: Wuxing | LineInHexagram | LinePosition | BranchPoint) -> YongshenRelations:
        """显式给出五行、本盘爻或命中位置。爻位对象指本爻，命中位置按来源解析。"""
        if isinstance(use, BranchPoint):
            use = self.resolve_line(use).wuxing
        if isinstance(use, LinePosition):
            use = use.origin
        if isinstance(use, LineInHexagram):
            if not any(use is x for x in self._actual_lines):
                raise ValueError("use an original, transformed or hidden line of this chart")
            use = use.wuxing
        return YongshenRelations.for_element(use, self._points)
