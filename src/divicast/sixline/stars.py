"""日干、日支、月建各自取煞。所取地支与实际命中爻位分别保留。"""

from dataclasses import dataclass
from enum import StrEnum

from ..base.serialization import Serializable, Symbol
from ..entities.daemon import Daemon
from ..entities.ganzhi import Dizhi, SixtyJiazi, Tiangan
from ..rules import TianyiMethod
from .relations import ActualLinePoint, BranchPoint
from .rules import SixLineRules, YangrenMethod


class StarBasis(StrEnum):
    DAY_STEM = "日干"
    DAY_BRANCH = "日支"
    MONTH_BRANCH = "月建"


@dataclass(frozen=True, slots=True)
class Shensha(Serializable):
    star: Symbol[Daemon]
    basis: StarBasis
    reference: Symbol[Tiangan] | Symbol[Dizhi]
    branches: tuple[Symbol[Dizhi], ...]
    hits: tuple[ActualLinePoint, ...]


def star_targets(
    day: SixtyJiazi,
    month: Dizhi,
    rules: SixLineRules,
) -> tuple[tuple[Daemon, StarBasis, tuple[Dizhi, ...]], ...]:
    g = day.gan.num
    tianyi = ("丑未", "子申", "亥酉", "亥酉", "丑未", "子申", "午寅", "午寅", "卯巳", "卯巳")[g]
    if day.gan == Tiangan.Geng and rules.tianyi == TianyiMethod.GENG_CHOU_WEI:
        tianyi = "丑未"
    lu = Dizhi["寅卯巳午巳午申酉亥子"[g]]
    blade = lu.next(-1 if rules.yangren == YangrenMethod.DIWANG and g % 2 else 1)
    # 以日支三合局的中神（将星）为基准。华盖在墓库，谋星与华盖相冲。
    general = Dizhi["子酉午卯"[day.zhi.num % 4]]
    season = ((month.num - 2) % 12) // 3
    stem, branch, monthly = StarBasis.DAY_STEM, StarBasis.DAY_BRANCH, StarBasis.MONTH_BRANCH
    return (
        (Daemon.Tianyiguiren, stem, tuple(Dizhi[z] for z in tianyi)),
        (Daemon.Yima, branch, (general.next(2),)),
        (Daemon.Taohua, branch, (general.next(-3),)),
        (Daemon.Wenchang, stem, (lu.next(3),)),
        (Daemon.Lushen, stem, (lu,)),
        (Daemon.Jiesha, branch, (general.next(5),)),
        (Daemon.Huagai, branch, (general.next(4),)),
        (Daemon.Jiangxing, branch, (general,)),
        (Daemon.Tianxi, monthly, (Dizhi["戌丑辰未"[season]],)),
        (Daemon.Tianyi, monthly, (month.next(-1),)),
        (Daemon.Yangren, stem, (blade,)),
        (Daemon.Zaisha, branch, (general.chong(),)),
        (Daemon.Mouxing, branch, (general.next(-2),)),
    )


def locate_stars(
    day: SixtyJiazi,
    month: Dizhi,
    rules: SixLineRules,
    points: tuple[BranchPoint, ...],
) -> tuple[Shensha, ...]:
    refs: dict[StarBasis, Tiangan | Dizhi] = {
        StarBasis.DAY_STEM: day.gan,
        StarBasis.DAY_BRANCH: day.zhi,
        StarBasis.MONTH_BRANCH: month,
    }
    return tuple(
        Shensha(star, basis, refs[basis], targets, tuple(p for p in points if p.branch in targets))
        for star, basis, targets in star_targets(day, month, rules)
    )
