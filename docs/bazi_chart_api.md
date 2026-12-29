# divicast 八字模块 · Python API 与输出 Schema 1.1

[标准报告示例](../examples/bazi_example.py) · [领域查询示例](../examples/bazi_chart_api.py) · [输出 JSON Schema](../src/divicast/birth_chart/schema.json) · [覆盖范围](bazi_output_coverage.md)

## 1. 最短调用路径

```python
from datetime import datetime
from divicast.birth_chart import (
    BirthChart, BirthChartRules, Gender, MonthCommanderMethod, PillarPosition,
)

chart = BirthChart.from_normalized_time(
    datetime(1990, 8, 15, 14),
    Gender.Male,
    rules=BirthChartRules(month_commander=MonthCommanderMethod.SAN_MING_TONG_HUI),
)

# 原局月柱与指定时刻的岁运
natal_month = chart.natal.month
flow = chart.at(datetime(2008, 7, 3, 16, 56))
current = flow.major_cycle
relations = flow.relations(through=PillarPosition.FLOW_YEAR)
for event in relations.direct:
    print(event.name, event.positions, *event.values)

# 独立导出和组合报告
natal_month.to_dict(include={"ganzhi", "ten_god"})
chart.report().to_json(indent=2)

report = chart.report(
    datetime(2008, 7, 3, 16, 56),
    cycle_count=3,
    include_cycle_relations=True,
    flow_year=2008,
    include_month_relations=True,
    relations_through=PillarPosition.FLOW_YEAR,
)
report.to_dict()
report.to_json(indent=2)
```

`chart` 负责计算和查询。单柱、关系、神煞、原局和岁运结果都能独立导出。`chart.report()` 负责组合带版本的标准文档。无需导入 Tyme 或为各个对象选择转换函数。

## 2. 公开命名空间

八字统一从 `divicast.birth_chart` 导入。包根不重复导出同名对象。业务调用者通常只需 `BirthChart`、`Gender` 和可选的 `BirthChartRules`。其他名称供配置、类型标注、组合、校验输出时使用。

| 类别 | 公开名称 |
|---|---|
| 建盘与选项 | `BirthChart`、`Gender`、`BirthChartRules`、`DayHourBasis` 及第 4 节列出的 11 个规则枚举 |
| 时间与节月 | `CalendarTime`、`JulianLeapTime`、`TimeContext`、`BirthInfo`、`TermInstant`、`SolarMonth`、`MonthCommander`、`SeasonalState` |
| 原局与通用值 | `NatalDetails`、`PillarGroup`、`PillarDetails`、`HiddenStem`、`ElementCount`、`StemMatch`、`ShenshaHit` |
| 关系 | `PillarPosition`、`RelationScope`、`RelationPattern`、`RelationQualifier`、`RelationParticipant`、`Relation`、`FlowRelations` |
| 整柱匹配 | `PillarMatch`、`PillarMatchParticipant`、`PillarMatchPattern` |
| 层级比较 | `RelationComparison`、`RelationChange`、`RelationChangeKind`、`RelationBaseline` |
| 排运与查询 | `LuckTimeline`、`LuckStart`、`LuckOffset`、`LuckPhase`、`MajorCycle`、`ChildhoodYear`、`FlowYear`、`FlowMonth`、`TargetFlowDetails`、`PeriodSegment`、`PeriodDetails` |
| 组合报告 | `BirthChartReport`、`LuckReport`、`FlowReport` |
| 可选分析 | `HeuristicAnalysis`、格局候选枚举 `Geju` |

现有的共享值继续使用原定义，例如 `divicast.entities.ganzhi.SixtyJiazi`、`Tiangan`、`Dizhi`、`Shishen`、`Nayin`，以及 `divicast.entities.pillars.FourPillars`。`PillarGroup` 保存四个单柱明细，`FourPillars` 只保存四个干支。两者共用领域值。分析评分的子结构由 `HeuristicAnalysis` 的类型标注和字段字典描述，不增加同名的顶层调用入口。

`Serializable`、符号编码器、计算器、历史 `ZhuInfo`、内部缓存和装配步骤不列入公开 API。

## 3. 建盘和领域查询

### 两个时间工厂

```python
BirthChart.from_normalized_time(
    dt: datetime,
    gender: Gender,
    *,
    rules: BirthChartRules | None = None,
) -> BirthChart

BirthChart.from_local_time(
    local_dt: datetime,
    gender: Gender,
    *,
    timezone: str,
    day_hour_basis: DayHourBasis | Literal["civil", "apparent_solar"] = "civil",
    longitude: float | None = None,
    fold: Literal[0, 1] | None = None,
    rules: BirthChartRules | None = None,
) -> BirthChart
```

归一化输入使用无时区钟面。出生地工厂接受当地记录或已知瞬间。夏令时回拨的歧义时间用 `fold` 或显式偏移消歧，跳过的当地时间报错。真太阳时需经度和 `divicast[solar-time]`。`timezone` 为 IANA 名称，`longitude` 东正西负，范围为 −180° 至 180°。

### 查询清单

| 接口 | 类型 | 语义与变更 |
|---|---|---|
| `chart.birth` | `BirthInfo` | 归集出生时刻、性别、农历和时间上下文 |
| `chart.rules` | `BirthChartRules` | 每盘实际使用的规则，两个工厂都可读取 |
| `chart.pillars` | `FourPillars` | 现有共享四柱干支 |
| `chart.natal` | `NatalDetails` | 原局由 `pillars` 持有四个明细，保留便捷属性 |
| `chart.luck` | `LuckTimeline` | 现有排运查询入口，无隐含的导出范围 |
| `chart.luck.start` | `LuckStart` | 返回首运的时间、选节和折算依据 |
| `chart.luck.major_cycle(number, *, include_relations=False)` | `MajorCycle` | 从第 1 步开始，可选该步大运与原局的关系 |
| `chart.luck.major_cycles(count=10, *, include_relations=False)` | `tuple[MajorCycle, ...]` | 从首运开始的前 N 步，可逐步计算关系 |
| `chart.luck.childhood_years()` | `tuple[ChildhoodYear, ...]` | 出生至交首运间按立春裁剪的区间，出生即交运时为空 |
| `chart.luck.annual(year)` | `FlowYear` | 以立春年份查流年与小运，最早为出生所属立春年 |
| `chart.luck.flow_months(year)` | `tuple[FlowMonth, ...]` | 本年立春至次年立春的十二节月，年份 1 至 9998 |
| `chart.luck.period(year, *, include_month_relations=False)` | `PeriodDetails` | 整年明细、交运分段和十二节月，可逐月计算分段与关系 |
| `chart.at(target_dt)` | `TargetFlowDetails` | 现有时点查询，按实际瞬间确定阶段及当时生效的大运 |
| `flow.relations(through=PillarPosition.FLOW_MONTH)` | `FlowRelations` | 查询到指定层级，包含动态关系、整柱匹配和上一有效层级的组合变化 |
| `chart.heuristic_analysis` | `HeuristicAnalysis` | 按需计算并缓存原局的启发式分析结果 |
| `chart.report(...)` | `BirthChartReport` | 唯一的标准报告组装入口 |

保留 `chart.birth_datetime`、`chart.gender`、`chart.time_context` 以及 `chart.luck.forward`、`birth_flow_year`、`selected_jie`、`start_offset`、`start_at`、`start_age` 等只读便捷访问。它们转发到同一份数据，不重复存储。`chart.at()` 不受报告所请求大运步数的限制。

归一化盘的 `target_dt` 使用无时区 `datetime`，也可接受无时区的 `JulianLeapTime`。出生地盘要求目标为带偏移的 `datetime`。`flow.target_at` 记录目标时刻。出生地盘按出生地时区展示，可以同时读取 `flow.time_context.instant_utc`。`chart.at()` 从不取系统当前时间。

## 4. 逐盘规则

`BirthChartRules` 是不可变、仅接受关键字参数的类型。构造时接受对应枚举或下表的字符串，读取已启用的选项得到枚举。只传需要改变的选项。报告始终列出全部 11 项实际取值，含显式关闭的 `null`。`DayHourBasis` 属于出生地工厂，放在时间上下文中。

| 配置键 | 枚举 | 默认值 | 允许的取值 | 含义 |
|---|---|---|---|---|
| `day_rollover` | `DayRollover` | `00:00` | `00:00`、`23:00` | 日界 |
| `luck_start_method` | `LuckStartMethod` | `tyme_seconds` | `tyme_seconds`、`traditional_double_hours`、`lunar_minutes` | 起运折算 |
| `minggong` | `MinggongMethod` | `eightchar_own_sign` | `eightchar_own_sign`、`month_hour_simple`、`null` | 命宫 |
| `minggua` | `MingguaMethod` | `bazhai` | `bazhai`、`bazhai_lichun`、`null` | 命卦 |
| `minor_fortune` | `MinorFortuneMethod` | `child_limit` | `child_limit`、`hour_pillar`、`fixed_start` | 小运 |
| `taiyuan` | `TaiyuanMethod` | `month_pillar` | `month_pillar`、`before_300_days` | 胎元 |
| `life_stage` | `LifeStageMethod` | `ten_stems` | `ten_stems`、`five_elements` | 十二长生 |
| `month_commander` | `MonthCommanderMethod` | `null` | `san_ming_tong_hui`、`zi_ping_zhen_quan_ping_zhu`、`null` | 人元司令 |
| `season` | `SeasonMethod` | `four_seasons` | `four_seasons`、`earth_last_18_days` | 旺相休囚死 |
| `tianyi` | `TianyiMethod` | `geng_chou_wei` | `geng_chou_wei`、`geng_yin_wu` | 天乙贵人 |
| `sanqi` | `SanqiMethod` | `ordered_or_reversed` | `ordered_or_reversed`、`consecutive_forward` | 三奇贵人 |

## 5. 标准报告入口

```python
chart.report(
    target_dt: CalendarTime | None = None,
    *,
    cycle_count: int | None = None,
    flow_year: int | None = None,
    relations_through: RelationScope | None = None,
    include_cycle_relations: bool = False,
    include_month_relations: bool = False,
    include_analysis: bool = False,
) -> BirthChartReport
```

| 选择 | 生成内容 |
|---|---|
| 无参数 | `schema_version`、`library_version`、`birth`、`rules`、`natal` |
| `cycle_count=n` | 加 `luck`，含首运、童限和前 n 步大运，n 为正整数 |
| `include_cycle_relations=True` | 需同时给出 `cycle_count`，对 `luck.major_cycles[]` 每一步增加 `relations`，截止层级为 `major` |
| `target_dt=t` | 加 `flow`，含实际阶段、当前与下一步大运、小运、目标四柱、节月和限定范围的动态关系 |
| `flow_year=y` | 加 `period`，含本立春流年、实际阶段分段和十二流月 |
| `include_month_relations=True` | 需同时给出 `flow_year`，对 `period.months[]` 每个节月增加 `segments`，每段算到 `flow_month` |
| `relations_through=...` | 只改变 `flow.relations` 的计算范围，省略时算至流月。显式指定时必须同时提供 `target_dt` |
| `include_analysis=True` | 附加原局的启发式评分、喜忌和格局候选。默认关闭 |

四个章节可以自由组合。只要传入目标时间就可以查当前运，无需传 `cycle_count`。传入年份时也无需传目标时刻。两者一起传时，各自使用明确的参数，允许比较不同时期。`period.annual.year` 与 `flow.flow_year` 分别记录两个范围。`flow_year` 指立春年，不表示公历 1 月 1 日至 12 月 31 日。

报告类的未请求章节在 Python 上读取为 `None`，JSON 中省略其键。传入 0、负数、布尔值作为步数或年份，传入出生之前的完整流年查询小运，或请求超出可表达的起点和区间，均应报错并指明参数。`period` 要求年份在 `max(1, birth_flow_year)` 至 9998 范围内。最后一步大运起点可表示但终点超出 9999 时，保留该步，`end_at` 与下一步为空。

### 时点与全年

以 [完整样例](../examples/bazi_example.py) 为例，1990-08-15 14:00 男命，已归一化时间。2008 年立春流年是戊子。

| 时段，含起点且不含终点 | 当前大运 | 对应字段 |
|---|---|---|
| 2008-02-04 19:00:24 到 2008-07-03 16:56:00 | 第一步乙酉 | `period.segments[0].major_cycle` |
| 2008-07-03 16:56:00 到 2009-02-04 00:49:48 | 第二步丙戌 | `period.segments[1].major_cycle` |

`period.segments[]` 是流年与实际排运阶段的交集。每段有裁剪后的 `start_at` 和 `end_at`，内部 `major_cycle` 始终保留这步大运的真实起止时间。`period.months[]` 是同一流年的独立节月表，月内也可能交运。月首历日 `calendar_start` 适合日期表，时刻归属读取 `start.at` 和 `end.at`。

### 逐月查交运

`chart.luck.flow_months(year)` 只查节月日历。`chart.luck.period(year, include_month_relations=True)` 把每个节月与当年各排运阶段求交集，为每段计算原局、生效大运、流年和流月的关系。两个查询都保留十二个节月。首个节月从立春开始，`index` 为 1，对应 Python 的 `months[0]`。

沿用上面的命盘，2008 年第五节月为戊午月。芒种到小暑之间恰好交运一次。

| `period.months[4].segments` | 起点（含） | 终点（不含） | 大运 |
|---|---|---|---|
| 第 1 段 | 2008-06-05 15:11:44 | 2008-07-03 16:56:00 | 乙酉 |
| 第 2 段 | 2008-07-03 16:56:00 | 2008-07-07 01:26:49 | 丙戌 |

普通节月只有一段。交运恰在节月边界时，新月第一段直接使用新运。每段连续且非空，无需取月中某一天代表全月。流年和节月都用 `PeriodSegment`，分别算到 `flow_year` 和 `flow_month`。查询某个时刻时，使用与分段相同的截止层级即可核对关系。

```python
period = chart.luck.period(2008, include_month_relations=True)
month = period.months[4]
if month.segments:
    for part in month.segments:
        print(part.start_at, part.end_at, part.phase, part.relations.direct)
        assert chart.at(part.start_at).relations() == part.relations
```

### 排运阶段

| `phase` | `major_cycle` | `next_major_cycle` | `minor` | 岁运关系 |
|---|---|---|---|---|
| `before_birth` | null | null | null | 空数组 |
| `childhood` | null | 第一步 | 生效小运 | 不含大运柱 |
| `major` | 当前步 | 下一步或表示上界的 null | 生效小运 | 可包含大运柱 |

表龄等于立春年编号或大运表年编号减出生历法公历年再加一。首个立春年可能为表龄 0。`year_range` 和 `age_range` 为两个含端点的表格编号，不能据此推断交运。`period.annual.minor` 是该年的表中小运，仅在出生后有效。按实际时刻判断以 `flow.minor` 为准。

### 关系范围与层级比较

`chart.at(t).relations(through=...)` 返回 `FlowRelations`。同样的对象可从 `report.flow.relations`、大运明细和任一流年、节月分段的 `relations` 读取。时点对象的 `relations()` 是按需查询方法，直接导出 `chart.at(t).to_dict()` 不会执行它。需要带关系的时点报告时，使用 `chart.report(target_dt=t, relations_through=...)`。

| `FlowRelations` 的导出字段 | 含义 |
|---|---|
| `through` | 截止柱位。依次为 `PillarPosition.MAJOR`、`FLOW_YEAR`、`FLOW_MONTH`、`FLOW_DAY`、`FLOW_HOUR`，这五项构成 `RelationScope`。小运不参与计算 |
| `events` | 当前仍成立、至少有一个岁运柱参与的基础关系。纯原局关系存于 `natal.relations` |
| `pillar_matches` | 至少有一个岁运柱参与的整柱匹配。纯原局匹配存于 `natal.pillar_matches` |
| `comparison` | 与加入最后一柱之前的有效范围相比，哪些组合被补齐或扩展。尚未出生，或童限时单查大运，返回 `null` |

Python 的 `direct`、`background` 按参与柱位是否包含 `through` 把 `events` 分成互斥的两组，保留各自的原有顺序。`direct_matches`、`background_matches` 对 `pillar_matches` 做相同筛选。四个属性不重复写入 JSON。原始记录的 `participants[]` 逐项绑定 `position` 和 `value`，同字不同柱位分别保留。`name`、`positions`、`values` 仅供 Python 便捷读取。

`comparison.against` 以 `RelationBaseline` 标记上一有效层级。大运对照 `natal`，流年对照 `major`（童限时对照 `natal`），流月、流日、流时依次对照 `flow_year`、`flow_month`、`flow_day`。基准取同一时间范围内少加一层时的结果，不能将其理解为上一个月或上一年。

| `comparison.changes[].kind` | `before` | `after` |
|---|---|---|
| `completed` | 缺一支的半合或拱合 | 原有两柱加上本层补入的缺支，构成三合 |
| `expanded` | 已有自刑 | 同一支增加本层柱位，原参与柱全部保留 |

两端均为完整 `Relation`。计算先比较两个范围的全部关系，再筛出动态事件，因而 `before` 可以是一条纯原局关系。`after` 是本层直接参与的事件。普通新出现的合冲等只在当前关系中列出，未发生上述两类变化时 `changes` 为空数组。

以本页命盘的 2026-03-10 12:00 为例，计算到流年时有 7 条动态关系。加入卯月后，时支未与大运亥的拱合由亥卯未三合取代。当前仍在的背景关系有 6 条，流月直接参与 5 条，共 11 条。若需要原来的 7 条，应重新调用 `flow.relations(PillarPosition.FLOW_YEAR)`，仅筛选背景会漏掉先前的拱合。

### 整柱匹配

`PillarMatch.participants` 恰有两个不同的柱位，每项的 `value` 为 `SixtyJiazi`，JSON 中写完整干支。基础关系中的参与值仍是单个天干或地支。

| `PillarMatchPattern` | JSON | 同一对柱必须满足的条件 |
|---|---|---|
| `SAME_GANZHI` | 干支相同 | 两个完整干支相同。若位置是大运与流年，可据此识别岁运并临 |
| `STEM_BRANCH_COMBINATION` | 天合地合 | 天干五合且地支六合 |
| `STEM_BRANCH_CLASH` | 天冲地冲 | 天干冲且地支六冲。单有五行相克不满足条件 |

例如癸巳与戊申匹配天合地合，基础关系中的戊癸五合、巳申六合和巳申六破同时保留。库只记录匹配条件，不推断成化、力度或吉凶。

## 6. 字段组织和序列化

### 统一值对象

- `PillarDetails` 适用于原局四柱、大运、小运、流年、流月和流日流时。在原局与流时的四柱组内，`year`、`month`、`day`、`hour` 直接是单柱。在大运、流年、节月行等有其他元数据的记录中，`pillar` 是单柱。小运位置 `minor` 直接是单柱。
- `natal.pillars.month` 与 `natal.month` 指向同一对象。`flow.pillars.year` 与 `flow.year` 同理。JSON 只保留 `pillars` 下的一份。单柱含星运、自坐、纳音、旬及本柱旬空。`main_stem` 读取藏干首项，`xun_void` 与落在某柱的空亡神煞分别表达。
- `natal.elements` 依次列出木火土金水。`visible` 是明干加地支，不含藏干。`natal.roots` 逐处记录明干与同五行藏干，`exact` 表示同字。`natal.exposures` 和 `natal.void_hits` 为 Python 筛选属性。`natal.shensha` 保留每次独立查法的依据和命中，拒绝按星名提前去重。
- `Relation.element` 仅记录组合对应的五行。`missing_branch` 表示半合和拱合的缺支。
- `heuristic_analysis` 中的评分和候选只反映[本库的筛选规则](bazi_module.md#启发式分析)。`geju.candidate` 是首个命中的候选，`geju.basis` 说明实际用到的条件。Python 程序按 `Geju` 枚举识别候选，JSON 使用中文名称，避免解析说明文字。`wuxing.items` 中的 `stem_and_hidden_count` 统计明干和藏干。
- `chart.natal` 只含原局，出生记录由 `chart.birth` 提供。`birth.term_day` 按 Tyme 历日从 1 计，节气名称与交节时刻在 `natal.solar_month.current_term`。节月起止依据十二节，当前二十四节气可能处在节月中间。

### 序列化能力

```python
value.to_dict(*, include=None, exclude=None) -> dict[str, object]
value.to_json(*, include=None, exclude=None, indent=None) -> str
type(value).json_schema() -> dict[str, object]
BirthChartReport.json_schema() -> dict[str, object]
```

`to_dict()` 输出可直接编码的 JSON 数据，时间和领域符号都转换为约定形式。`include`、`exclude` 沿用 Pydantic 的嵌套选择规则，支持 `__all__`。JSON Schema 取 `mode="serialization"`，包括已声明的计算属性。`chart` 与 `chart.luck` 是计算和查询入口，不自动遍历它们的状态。复用原有的共享符号和干支，不向六爻公开值强行增加八字输出策略。

```python
selected = chart.natal.month.to_dict(
    include={
        "ganzhi": True,
        "ten_god": True,
        "hidden_stems": {"__all__": {"stem", "role"}},
    }
)
first_three = [cycle.to_dict() for cycle in chart.luck.major_cycles(3)]
```

不可变的 dataclass 声明公开字段、符号编码和计算属性。组合报告由 Pydantic 选取和组织已有的值。以下划线开头的字段与计算属性在基类生成序列化规则时排除，嵌套时同样生效，`include` 不能重新启用。普通 `@property` 只提供 Python 读取，显式声明的计算属性才进入输出。需要遵守这些导出规则时使用 `to_dict()` 或 `to_json()`。

同一张盘的 `chart.heuristic_analysis` 和报告共享只读的五行、十神及十神家族评分映射。需要编辑评分时可修改 `to_dict()` 返回的独立字典，不会影响后续查询。

如果只需候选及其依据，可以单独导出该部分，省去整组评分。

```python
from divicast.birth_chart import Geju

geju = chart.heuristic_analysis.geju
if geju.candidate is Geju.LIU_JIA_QU_QIAN:
    print(geju.basis)
candidate = geju.to_dict()
```

| 情况 | 数据语义 |
|---|---|
| 未请求的可选章节 | 省略该键，例如只查原局就没有 `flow` |
| 未请求大运或流月关系 | Python 属性为 `None`，JSON 省略 `major_cycles[].relations` 或 `months[].segments`。时点和分段内引用的大运始终不带自己的 `relations` |
| 已请求的字段当时不适用、明确关闭或不可表示 | 保留 `null`，例如童限时的 `major_cycle` |
| 完成计算但没有匹配 | 使用 `[]`，例如出生即交运的童限表 |
| 按选择器删除字段 | 结果是调用者选择的片段，不能用整份报告的 Schema 宣称完整性 |

完整报告根固定写 `schema_version="1.1"` 和实际包版本。单柱等独立值不重复写版本。每份严格校验文件只对应声明的版本。业务自定义报告自行管理版本。

### 时间与精度

时间字符串使用 ISO 8601，秒为必填，允许 1 至 6 位小数。归一化时间无偏移。出生地盘以具体瞬间、IANA 时区、固定东八区历法时刻和排日时柱钟面分别表达。历史偏移含秒时以等价 UTC 保存 `birth.at` 或 `flow.target_at`，对应的 `time_context` 保留 IANA 时区和实际瞬间。当地出生与查询可能有不同偏移量。`day_hour_basis` 为 `civil` 或 `apparent_solar`。

`CalendarTime` 通常表现为时间字符串。儒略历有而 Python datetime 无法表达的世纪闰日使用 `JulianLeapTime` 对象，禁止以相邻日期替代。十年交运周年、1582 年缺失历日、9999 年上界沿用 [历法边界规则](#历法边界)。`solar_month.within_bounds` 为 false 时保留有符号间隔，司令为空，沿用[已确认的历史偏差](known_issues.md)。

## 7. 与旧版的差异

### 从 0.3.x 升级

0.4.0 的 `flow.relations(...)` 直接返回 `FlowRelations`。原先遍历元组的代码应改为遍历 `flow.relations(...).events`。原局的 `natal.relations` 仍是元组。八字报告 1.1 新增原局整柱匹配，动态关系增加 `pillar_matches` 与 `comparison`。大运和流月的扩展字段按需生成。校验旧存档时使用其对应版本的 Schema，无需重算。

### 从 0.2.x 升级

| 旧版写法 | 当前写法 |
|---|---|
| `StandardBirthChartOutput`、`to_standard_format(chart, target_dt)` | `BirthChartReport`、`chart.report(...)` |
| `personal_info`、`natal_chart.calc_rules` | `birth`、`rules` |
| `natal_chart.four_pillars.month.pillar` | `natal.pillars.month.ganzhi` |
| `earthlyBranch.hiddenStems` | 单柱的 `hidden_stems` |
| `luck_cycles.major_cycles[].annual_details[]` | 大运表 `luck.major_cycles` 与独立的流年查询 `chart.luck.annual(y)`、`period` |
| `target_flow.year_pillar` 及同级派生字段 | `flow.pillars.year` |
| `target_flow.flow_months` | `period.months` |
| `heuristic_analysis.relations.events` 和 `by_pillar` | `natal.relations`，动态关系单列 |
| 旧构造和 `create()`、`ZhuInfo`、`yearzhu` 等 | 两个时间工厂、`chart.natal` 和统一单柱类型 |

不再并行维护旧版报告、旧 JSON 别名或兼容开关。裸构造、`get_eightchar_provider`、`calc_eightchar`、`assemble` 和 `analyze` 不属于目标公开接口。终端绘制不参与数据契约。调用方需按新字段迁移。旧命令和 Skill 未在本轮改动。

## 8. 验证与计算依据

运行 `uv run python -m unittest tests.test_birth_flow_relations tests.test_birth_month_segments tests.test_birth_report` 可核对整柱匹配、层级变化、月内分段和输出 Schema。修改模型后，在仓库根目录运行 `uv run python scripts/generate_schemas.py`，从公开类型重新生成随包发布的 Schema。

Schema 1.1 只约定数据导出。可以用 `BirthChartReport.json_schema()` 检查完整报告的 JSON 结构。库不支持从报告或独立片段反序列化出 Python 排盘对象。时点 JSON 省略了后续关系查询所需的原局状态。要查询其他时间、重新选择关系范围或更改计算规则，请保留原始出生记录和配置，通过时间工厂建盘。`BirthChartRules` 仍支持从配置构造。

### 历法边界

后续大运始终以首运时刻为基准，每步加十个公历年。闰日落在平年时取二月末，闰年恢复原日。周年落入 1582 年 10 月 5 至 14 日时顺延至 10 月 15 日同一钟点，不移动后续周年。直接传入缺失历日仍会报错。儒略历特有的世纪闰日用 `JulianLeapTime` 保留年月日和钟面。[边界测试](../tests/test_birth_boundaries.py)

### 分日与月令本气

[《三命通会》卷二·论人元司事](https://zh.wikisource.org/wiki/三命通會/卷二#论人元司事)和[《子平真诠评注》分野表](https://sajumania.com/ebook/to01-04/to01-04-03.htm)采用不同段长。两者均按各自表中的月序和名称处理。遇到艮土、坤土，`commander.element` 为土，`stems` 留空。分野表申月开头的戊己土同时保留两个天干。司令可以与支中本气不同，甚至可能取到常规藏干表之外的天干。

例如归一化的 2024-02-16 12:00 为寅月，月支本气恒为甲。按第一个表取甲，按第二个表取丙。查当前段用 `solar_month.commander.start_at` 和 `end_at`。未选择算法时司令为 `None`。沿用项目[历史交节偏差](known_issues.md)的时刻若落在 Tyme 归属节月之外，`within_bounds` 为假，保留有符号的交节距离，司令也为空。日期型流月表仍按 Tyme 历日取月首，不能据此推断交节当天的时刻归属。

### 查表与公式

三合局仅有两支在场时，含子午卯酉中神记半合，缺中神记拱合，`missing_branch` 记录缺支。三支齐全时仅报三合。不同柱位即使同字也分别参与，`element` 只表示对应五行。[半合与拱合的取法](https://www.fateclick.com.tw/bazi/guanxi/banhe)

小运均按立春换年。默认 `CHILD_LIMIT` 从时柱按表龄走，年初至立春之前出生的首个流年编号比出生公历年小一，故表龄为 0，取时柱本身。`HOUR_PILLAR` 从出生所属立春年计一岁，时柱顺逆走一位，每过一次立春再走一位。`FIXED_START` 在出生所属立春年男从丙寅顺行、女从壬申逆行。[《三命通会》卷二论小运](https://zh.wikisource.org/wiki/三命通會/卷二#论小运)记载了从时柱与固定干支起运两种取法。立春年编号是本库的边界约定。选项只改变小运，表龄字段不随之改动。

- `minggua` · `MingguaMethod`。`BAZHAI_LICHUN` 用立春年替代农历年，沿用同一九宫算法。也可关闭。[立春年查法](https://knowyourbazi.com/zh-hans/bazhai/)

- `taiyuan` · `TaiyuanMethod`。默认月干进一、月支进三。`BEFORE_300_DAYS` 从历法日期回退 300 个历日，保留原时分秒，取该时刻的节月柱。出生地盘以固定东八区计算。[《三命通会》卷二论胎元](https://zh.wikisource.org/wiki/三命通會/卷二)

- `life_stage` · `LifeStageMethod`。默认十干阳顺阴逆，戊己随丙丁。`FIVE_ELEMENTS` 五行顺行，水土同生申。影响星运、自坐和读取星运的原有评分。禄神和日禄归时仍按十干临官。[水土同生申的记载](https://zh.wikisource.org/zh-hans/三命通會_(四庫全書本)/卷02)

- `season` · `SeasonMethod`。默认春木、夏火、秋金、冬水旺。`EARTH_LAST_18_DAYS` 在各季末 18 天改为土旺。旺行所生为相、生旺行为休、克旺行为囚、旺行所克为死。[《五行精纪》](https://zh.wikisource.org/zh-hans/五行精紀)

- `tianyi` · `TianyiMethod`。庚干取丑未，`GENG_YIN_WU` 取寅午。年干与日干各自查四支。[《选择纪要》记录的两种口诀](https://zh.wikisource.org/zh-hans/選擇紀要/上編)

- `sanqi` · `SanqiMethod`。保留顺逆隔柱取法，`CONSECUTIVE_FORWARD` 只取连续且顺排的三干。[三奇的顺逆差异](https://zh.wikisource.org/wiki/三命通會/卷三)
- [基础对照](../tests/test_birth_reference_tables.py)逐一核对天干十神、十二长生、藏干成员与本气、胎元胎息、命身宫和旬空。命宫按节月逆布后顺排生时至卯，身宫按节月顺布后逆排生时至酉，宫干按年干起月。参考[《渊海子平》](https://zh.wikisource.org/wiki/淵海子平大全)、[《三命通会》卷五](https://zh.wikisource.org/wiki/三命通會/卷五)及[身宫取法](https://xuebz.com/baike/gongwei/shen-gong)。
- [神煞测试](../tests/test_birth_shensha_audit.py)逐柱检查名称与来源，详见[输出集合与回归范围](bazi_output_coverage.md)。部分规则可由三合局、禄位、干支位移和旬空独立推导，其余采用对照表。查法参考[《三命通会》卷三](https://zh.wikisource.org/wiki/三命通會/卷三)、[常用神煞出处与取法](https://baziseal.com/zh-hans/symbolic-stars)、[隔角](https://xuebz.com/baike/shensha/ge-jiao-sha)和[披头](https://www.cantian.asia/wiki/ja/shensha/pitou/)。年日并查时保留两个来源，学堂和词馆兼取年柱纳音与日干，天罗地网兼取年日支配对与年柱纳音查日支。天官贵人保留原表的庚见丑，另有[庚见亥](https://www.mingcharts.com/article/tianguan-guiren-chafa)等异说。覆盖全部已接入的神煞只表明当前取法可复现，尚无统一底本能证明所有版本都应相同。
