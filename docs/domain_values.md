# 符号、干支与四柱领域对象

六爻和八字共用两个基础值对象：

- `divicast.entities.ganzhi.SixtyJiazi`：一个合法的六十甲子干支。
- `divicast.entities.pillars.FourPillars`：按年、月、日、时定位的四个 `SixtyJiazi`。

两者都是 `frozen=True, slots=True` 的 dataclass，按值比较、可哈希，适合用作字典键。
构造时会检查类型；`SixtyJiazi` 还会检查天干与地支的阴阳配对。

## 符号与能力协议

`MetaphysicalSymbol` 是命理术数符号的枚举基类，保留整数编码查找、中文名查找
和 `next()` 循环遍历。`num`、`chinese_name` 为只读属性，成员的元组 `value`
保持原值。成员采用 Enum 的相等语义，不再等于整数或其他枚举类型的同编码成员；
需要编码时显式读取 `.num` 或使用 `int(member)`。

`next()` 按声明顺序移动，支持负数和跨多圈步长。五行、阴阳等关系由相应类型
提供 `.wuxing`、`.yinyang` 属性；干支关系模式提供 `.relation_type`、`.position_kind`。
基类不再注册通用的 `belongs_to` 关系。

调用方按所需能力标注 `HasWuxing`、`HasYinYang` 或 `HasGanzhi`，具体对象无需
继承这些协议：

```python
from divicast.entities.ganzhi import Tiangan
from divicast.entities.protocols import HasWuxing
from divicast.entities.wuxing import Wuxing


def element_of(symbol: HasWuxing) -> Wuxing:
    return symbol.wuxing


assert element_of(Tiangan.Jia) is Wuxing.Wood
```

协议支持 `isinstance`，但运行时检查只确认成员存在，不验证返回值类型或领域合法性。

## 构造和使用

```python
from dataclasses import replace

from divicast.entities.ganzhi import Dizhi, SixtyJiazi, Tiangan
from divicast.entities.pillars import FourPillars

day = SixtyJiazi(Tiangan.Bing, Dizhi.Wu)
assert day == SixtyJiazi.parse("丙午")

pillars = FourPillars(
    year=SixtyJiazi.parse("甲辰"),
    month=SixtyJiazi.parse("庚午"),
    day=day,
    hour=SixtyJiazi.parse("乙未"),
)
assert str(pillars) == "甲辰 庚午 丙午 乙未"
assert pillars.day is day

# 遍历顺序固定为年、月、日、时。
assert tuple(pillars) == (pillars.year, pillars.month, pillars.day, pillars.hour)

# 修改某柱时创建新值，原值保持不变；replace 同样执行构造校验。
other = replace(pillars, day=SixtyJiazi.parse("丁未"))
assert other != pillars
```

`FourPillars` 表达四柱的值。它不保存历法规则、出生时间、性别或分析结果，
也不验证四柱之间的历法对应关系、保证其对应某个实际时刻。

## 历法边界和排盘入口

```python
from datetime import datetime

from divicast.birth_chart.birth import BirthChart
from divicast.entities.misc import Gender
from divicast.sixline import DivinatorySymbol
from divicast.time_utils import create_four_pillars

dt = datetime(2026, 9, 16, 23)
rules = {"zi_hour": "lunar_sect2_day_same"}
pillars = create_four_pillars(dt, calc_rules=rules)

birth_chart = BirthChart.from_normalized_time(dt, Gender.Male)
assert birth_chart.pillars == pillars
assert birth_chart.natal.day.ganzhi == birth_chart.pillars.day
assert birth_chart.heuristic_analysis.geju.candidate is not None

sixline = DivinatorySymbol.from_line_values([7] * 6, now=dt, bazi=pillars)
assert sixline.bazi is pillars
assert sixline.calendar.pillar_source == "provided"
```

使用 `from_normalized_time` 接收归一化钟面，使用 `from_local_time` 接收出生地记录。

`create_four_pillars()` 负责调用历法，并返回领域 `FourPillars`。
已有 Tyme `EightChar` 时，使用 `four_pillars_from_tyme()` 转换；该适配函数
不重新排历法、不选择流派，也不修改全局 provider。领域对象不依赖 Tyme。

各入口的既有默认规则保持如下：

| 入口 | 默认 `zi_hour` |
| --- | --- |
| `create_four_pillars()`、六爻时间起盘 | `default_next_day`：23 点换日 |
| 八字工厂 | 零点换日，晚子时日柱仍属当天（旧标识 `lunar_sect2_day_same`） |

两个系统的常规日期在相同时间和相同规则下使用一致的四柱取法。十九世纪深夜交节的例外见[历法边界](known_issues.md)。
六爻显式传入 `bazi=FourPillars(...)` 时，不能同时传入 `calc_rules`；
其来源仍标记为 `provided`，不声称它由显示时间推算。

## 命盘信息与输出

完整排盘时，`birth_chart.pillars` 和六爻的 `bazi` 共享不可变的 `FourPillars`。六爻仅传 `month_day` 时 `bazi` 为 `None`，月支和日柱可直接读 `chart.month_branch` 和 `chart.day`。八字 `birth_chart.natal.pillars` 是含四个 `PillarDetails` 的 `PillarGroup`。每一柱的 `ganzhi` 对应原始四柱里的 `SixtyJiazi`，同时提供相对原局日主的十神、藏干和十二长生。原局、大运、小运、流年和各级流时均使用同一类型。参见[八字标准输出](bazi_chart_api.md)。

## Python API 迁移

本次移除了重复容器，没有保留旧类型别名。

| 原用法 | 当前用法 |
| --- | --- |
| `ValuedMultiton`、`ValuedMultitonMeta` | `MetaphysicalSymbol`、`MetaphysicalSymbolMeta` |
| `symbol.belongs_to(Wuxing)`、`symbol.belongs_to(YinYang)` | 支持该关系的类型使用 `.wuxing`、`.yinyang`；参数按能力协议标注 |
| `pattern.belongs_to(RelationType/GanZhi)` | `.relation_type`、`.position_kind` |
| `symbol == 0`、跨枚举比较同编码成员 | 明确比较 `.num`，或直接比较同类型枚举成员 |
| 给 `symbol.num/chinese_name` 赋值 | 成员元数据只读，需要其他值时选择对应成员 |
| `symbol.to_dict()` | `.name`；旧方法仍返回成员名，但已弃用 |
| `time_utils.GanzhiPair(gan, zhi)` | `entities.ganzhi.SixtyJiazi(gan, zhi)` |
| `sixline.divinatory_symbol.Ganzhi(gan, zhi)` | `entities.ganzhi.SixtyJiazi(gan, zhi)` |
| `sixline.divinatory_symbol.Bazi(...)` | `entities.pillars.FourPillars(...)` |
| 从 `time_utils` 导入 `FourPillars` | 从 `entities.pillars` 导入领域 `FourPillars` |
| `create_bazi(dt, calc_rules=...)` | `time_utils.create_four_pillars(dt, calc_rules=...)` |
| `Bazi(..., bihour=value)`、`bazi.bihour` | `FourPillars(..., hour=value)`、`bazi.hour` |
| `pair.as_sixty_jiazi()` | 已经是 `SixtyJiazi`，直接使用 |
| `ZhuInfo`、`chart.yearzhu` | 在 `chart.natal.year` 等柱位读取不可变的 `PillarDetails` |
| `BirthChart(...)` 或 `BirthChart.create(...)` | 使用时间工厂，直接查询 `chart.natal`、`chart.luck`、`chart.at(t)` |
| 八字 `to_standard_format(...)` | `chart.report(...)` |

领域对象不再继承 tuple，不支持下标、切片、`_asdict()`、`_replace()` 或与普通
tuple 的相等比较。使用具名属性读取、`dataclasses.replace()` 创建修改后的值。
`FourPillars` 提供有序遍历，因此仍支持四柱解包；`SixtyJiazi` 使用 `.gan`、`.zhi` 读取。
