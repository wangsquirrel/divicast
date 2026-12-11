# 八字排盘的出生地时间与起运折算方案

本文记录已实现的接口及验收约定，适用于八字模块 `BirthChart`。新 API 按输入的时间含义提供两个工厂，原构造函数和 `create` 作为弃用接口保留。子时换日、日时柱采用的钟面、起运折算方法各自独立。沿用 Tyme 1.5.1 的交节结果，包括[已接受的历史偏差](known_issues.md#历史交节延迟影响月柱和起运选节)。

## 1. Python 调用接口

### 两个工厂与一份规则

推荐从 `divicast.birth_chart` 导入 `BirthChart`、`BirthChartRules` 和 `Gender`。工厂名称说明调用方提供的是什么时间。两个工厂都返回完全装配好的命盘，均可直接传给现有的 `to_standard_format`。

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class BirthChartRules:
    day_rollover: Literal["00:00", "23:00"] = "00:00"
    luck_start_method: Literal["tyme_seconds", "traditional_double_hours"] = "tyme_seconds"
    minggong: Literal["eightchar_own_sign", "month_hour_simple"] | None = "eightchar_own_sign"
    minggua: Literal["bazhai"] | None = "bazhai"

@classmethod
def from_normalized_time(
    cls, dt: datetime, gender: Gender, *, rules: BirthChartRules | None = None,
) -> Self: ...

@classmethod
def from_local_time(
    cls, local_dt: datetime, gender: Gender, *, timezone: str,
    day_hour_basis: Literal["civil", "apparent_solar"] = "civil",
    longitude: float | None = None, fold: Literal[0, 1] | None = None,
    rules: BirthChartRules | None = None,
) -> Self: ...
```

- `from_normalized_time` 接受已归一化的无时区时间。年、月、日、时和起运都按传入钟面取值，与旧入口的时间含义一致。适合只存有归一化时间、需要复现旧盘，或只想更换起运算法的调用方。无法由这个输入还原出生的 UTC 瞬间。
- `from_local_time` 接受有时区依据的原始出生记录。它能分别按实际瞬间判交节、按当地民用时间或真太阳时定日时柱。已经自行换算真太阳时且仍持有原始记录的调用方，应传原始记录和经度，避免重复修正。
- `rules` 仅限关键字传入，省略或传 `None` 使用上列默认值。两个工厂共享这个不可变对象。构造规则时验证可选值，非法值报 `ValueError`；向工厂直接传字典或其他类型报 `TypeError`。配置文件可显式用 `BirthChartRules(**config)` 构造，拼错字段或误传输出标签会在建盘前被发现。
- `day_rollover` 以本盘日时柱钟面为准。两种取值在 23 点均按次日日干起子时，区别在于日柱是否同时进到次日。`minggong=None` 或 `minggua=None` 明确关闭对应计算，沿用既有盘面和标准输出的空值表示。起运算法取值见第 3 节。

### 如何增加排盘口径

两种时间工厂只负责解释输入。出生盘与目标流时共用同一套按盘生效的四柱计算规则，排运和标准输出读取这次计算的结果。增加规则时按变更的内容决定范围：

| 新需求 | 改动位置与验证重点 |
| --- | --- |
| 组合已有规则，例如 23 点换日配按时辰起运 | 复用一个具名的 `BirthChartRules` 实例即可。若还指定真太阳时，出生地工厂另需 `day_hour_basis` 和出生地经度。只持有已归一化钟面的工厂无法验证用户此前采用的时间基准。 |
| 增加已有步骤的一种算法，例如按分钟折算起运 | 扩展 `luck_start_method` 的取值和运行时校验，在折算处映射到 Tyme 的 `LunarSect2ChildLimitProvider`。用能区分分钟法与秒数法的样例验证折算余量、交运时刻和输出的方法名。两种工厂都自动取得这一能力。 |
| 增加独立的取法，例如相同日界下，晚子时取不同日干起时 | 保留 `day_rollover` 的含义，在确有第二种取法时增加有默认值的关键字规则。默认复现现行次日日干取时；按实际支持的日界与时干组合派发计算。出生盘和目标流时同时覆盖 23:00 与午夜，并在新盘输出中写明实际口径，旧标识仅用于能完整表达的组合。 |
| 改变年界、月界，或改变行运顺逆的依据 | 先确定新规则分别适用于哪些计算。例如改年界时，须分别指定出生年柱、判行运顺逆所用年干、目标流年和流月列表归属年的口径。再接入对应消费者，用同一组边界样例检查它们的关系。 |

首版采用库内维护的具名算法。调用方可以组合公开的规则值；添加全新的算法需要库发布新版本。若将来要发行有名称的流派预设，预设只展开为明确的规则值及适用的时间基准，计算仍走同一条路径，输出保留实际取值。新增独立规则的默认值须复现原有命盘，已有取值的含义保持稳定。

### 旧调用及迁移

| 旧写法或行为 | 新代码的对应写法 |
| --- | --- |
| `BirthChart(dt, gender)`、`BirthChart.create(dt, gender)` | `BirthChart.from_normalized_time(dt, gender)`。若输入本来就是原始出生记录且知道时区，可选 `from_local_time` |
| 第三个位置参数或 `calc_rules={"zi_hour": "default_next_day"}` | `rules=BirthChartRules(day_rollover="23:00")`；旧值 `lunar_sect2_day_same` 对应 `"00:00"` |
| `calc_rules={"minggong": "month_hour_simple"}` | `rules=BirthChartRules(minggong="month_hour_simple")`。旧程序若用其他字符串使某项返回空，迁移时显式设该项为 `None` |
| 自定义 `analysis_framework`、`favorability` 等历史输出标签 | 旧入口继续按原方式输出。新规则对象只列能选择的算法。依赖自定义标签的调用方可继续走旧接口，业务自定义标签在迁移时由调用方保存 |

新工厂可用的同一版本，将 `BirthChart.__init__(birth_solar, gender, calc_rules=None)` 和 `BirthChart.create(dt, gender, calc_rules=None)` 标为 deprecated。保留原导入路径、参数名、位置传参、naive 时间校验、规则字典的既有处理、默认算法及序列化结果。旧字典里原本被忽略的键仍按原语义处理，包括同名的 `luck_start_method`。旧入口继续使用当前 Tyme 起运 provider；新规则对象指定的是明确定义的算法，依赖进程级自定义 provider 的应用可留在兼容入口。

沿用项目已有的弃用标记机制，标记作用于两个调用入口，类本身仍是工厂返回的正式类型。每次直接使用旧入口只产生一次指向调用方的 `DeprecationWarning`，提示迁移到 `from_normalized_time`；新工厂调用共用的内部装配过程，不触发弃用告警。此次提案不设移除版本。

### 出生地记录示例与校验

`timezone` 是出生记录采用的 IANA 时区名，如 `Asia/Shanghai`。知道出生城市仍需明确当时的记时习惯。例如在乌鲁木齐出生、原始记录使用北京时间，应传 `Asia/Shanghai`。经度仅用于太阳时，以度为单位、东正西负。时区与经度不能相互推导。

```python
from datetime import datetime, timezone
from divicast.birth_chart import BirthChart, BirthChartRules, Gender
from divicast.birth_chart.output import to_standard_format

birth = datetime(2026, 2, 4, 4, 5)
civil = BirthChart.from_local_time(birth, Gender.Male, timezone="Asia/Shanghai")
solar = BirthChart.from_local_time(
    birth, Gender.Male, timezone="Asia/Shanghai",
    rules=BirthChartRules(luck_start_method="traditional_double_hours"),
    day_hour_basis="apparent_solar", longitude=87.62,
)
report = to_standard_format(solar, datetime(2026, 2, 3, 20, 5, tzinfo=timezone.utc))
```

输入约定如下：

| 输入 | 处理 |
| --- | --- |
| 无时区的 `local_dt` | 按 `timezone` 解释为出生记录上的民用钟面。夏令时回拨若产生两个有效瞬间，要求用工厂的 `fold=0/1` 指定第一次或第二次；跳时导致该钟面不存在则报 `ValueError`。通过两个候选往返 UTC、验证钟面并去重判定。无时区输入统一用工厂参数表达歧义，非零的 `datetime.fold` 提示改用该参数。 |
| 带时区的 `local_dt` | 表示已知瞬间，转换到指定出生时区。支持 UTC、固定偏移及 IANA 时区。输入自带 IANA 时区时也须验证 UTC 往返，拒绝虚构的跳时时刻。工厂的 `fold` 只用于有歧义的无时区输入。 |
| `day_hour_basis`、`longitude` | `civil` 使用当地法定钟面，包括该瞬间实际生效的夏令时。`apparent_solar` 必须给有限经度，范围为 −180° 至 +180°。民用模式允许提供经度作为地点信息，计算时不使用。 |
| 错误与默认 | 未知时间模式、折算法、非法经度或不适用的 `fold` 报 `ValueError`；时区查找失败保留标准库的 `ZoneInfoNotFoundError`。命盘保留实际使用的规则及解析后的时间。 |

## 2. 从出生记录推导四柱

出生地工厂保存民用时间、UTC 瞬间，以及用于日时柱的完整日期和钟面。下表定义该工厂的取值。归一化工厂用传入的同一钟面完成所有历法计算。各入口共用现有装配和分析过程，先计算最终四柱，再进入装配，以免先按旧入口算一张盘、替换四柱后留下旧日主或旧起运数据。

| 消费者 | 出生地工厂的取值和实现 |
| --- | --- |
| 年、月柱；出生节气及其交节时刻 | 将 UTC 瞬间转换为**固定 UTC+08:00**，去掉时区后传给 Tyme。在这个基准上判立春与十二节。出生节气第几天沿用当前 Tyme 日历口径。 |
| 日、时柱 | 按所选钟面取年月日时分秒，显式调用现有子时 provider，取结果的日柱、时柱。太阳时跨公历日时连日期一起移动。 |
| 日主、十神、神煞、生肖、胎元、胎息、命宫、身宫 | 以最终合成的四柱为准。用 Tyme 的公开构造函数 `EightChar(year, month, day, hour)` 和现有 `four_pillars_from_tyme` 装盘，然后走原有装配。简化命宫算法所需的农历月按下行口径取，时支取最终时柱。 |
| 农历出生日期和农历时辰、八宅命卦所需的农历年 | 统一取 UTC+08:00 瞬间对应的中国农历。现有 `lunar_birth` 字符串含农历时辰，与当地日时柱可能不同；字段说明应标明基准。西历星座按出生地**民用日期**取。 |
| 大运、流年、小运 | 顺逆和大运起点月柱取最终年、月柱；小运起点时柱取最终时柱；交节与起运时间按第 3 节计算。 |

**真太阳时及日期归属。** 通过可选安装项 `divicast[solar-time]` 引入 Astronomy Engine，只用于太阳位置。UTC 钟面加经度乘以 4 分钟/度，再加均时差，得到当地视太阳钟面。太阳时的公历日期采用**与出生地民用记录最近的日期**。具体计算如下，东经为正，均时差取视太阳时减平太阳时：

```text
原始修正秒数 = 240 × 经度 + 均时差秒数 − 当时实际生效的 UTC 偏移秒数
修正秒数 = (原始修正秒数 + 43200) mod 86400 − 43200
排日时柱用的日期时间 = 当地民用日期时间去掉时区 + 修正秒数
```

`mod` 取非负余数，恰好相距半天时选较早的钟面。加法在不带时区的完整日期时间上进行，普通午夜仍可进退一天。这样统一经度相差 360° 的两种写法，且只计一次夏令时。取日时柱前才截断到整秒，保留原始输入的微秒。出生瞬间、年柱、月柱、选节和交运终点均使用原先的历法时间。时区解析用标准库 `zoneinfo`，发行时声明 `tzdata` 作为无系统 IANA 库环境的后备。真太阳时缺少可选依赖时，显式提示安装命令。

**日期变更线验收例。** `Pacific/Kiritimati` 的 2026-01-02 12:00 是 UTC+14:00，对应 UTC 的 1 月 1 日 22:00。取西经 157.4°，Astronomy Engine 2.1.19 给出的均时差约 −225.61 秒。直接以 UTC 日期加西经会得到 **1 月 1 日** 11:26:38；按上式对民用钟面修正约 −33 分 22 秒，采用 **1 月 2 日** 11:26:38。两者都属午时。默认子时规则下，出生地工厂须输出「乙巳 戊子 **丙子 甲午**」，目标取相同瞬间也须得到这四柱。采用前一天会得到「乙亥日、壬午时」。该用例已通过出生地工厂验收。

均时差可用 Astronomy Engine 的公开 API 求得：取太阳的地心视位置，旋转到日期真赤道坐标求赤经，用格林尼治视恒星时减赤经再加 12 小时得到格林尼治视太阳时。它与同一瞬间 UTC 钟面的差归一化到 ±12 小时，再用于经度换算。UTC 近似 UT1 的误差属于此模式的精度边界。这个定义只需要经度。[独立 DE421 核验](../tests/fixtures/check_bazi_solar_clock.py)在 1900 至 2050 年每月 15 日 UT1 正午取样，共 1,812 个样本，均时差的最大绝对差为 0.145 秒。该比较只衡量统一时间尺度上的均时差。均时差算法和经度正负号由 divicast 集成，Tyme 名为 `SolarTime` 的类型表示公历时刻，本身不提供这项地点修正。[Astronomy Engine Python API](https://github.com/cosinekitty/astronomy/tree/master/source/python) · [美国海军天文台的均时差定义](https://aa.usno.navy.mil/faq/eqtime) · [Python 时区数据来源](https://docs.python.org/3/library/zoneinfo.html#data-sources)

**立春边界验收例。** 第 1 节的乌鲁木齐出生记录是北京时 2026-02-04 04:05，已过 Tyme 的 04:02:08 立春。东经 87.62° 的均时差约为 −13 分 49 秒，换算后的当地真太阳时约 01:41:40。民用模式应排「丙午 庚寅 己酉 丙寅」，真太阳时模式应排「丙午 庚寅 己酉 乙丑」。若把 01:41 整体交给 Tyme，年月会误排为「乙巳 己丑」。开发时可在两种钟面落在同一秒时复用一次四柱计算，否则分别取值并组装。

## 3. 起运折算及 Tyme 的复用边界

首版提供两种可按盘选择的方法。它们使用同一个出生瞬间、同一个节令和同一顺逆规则。对出生地工厂，两端均取固定 UTC+08:00 的 Tyme 时刻；传统时辰折算法也以这个基准划分两端的时辰，以便和 Tyme 的结果直接对照。出生地钟面模式只影响日时柱及其派生字段。

| 对外取值 | 直接调用的 Tyme 1.5.1 实例 | 输出区别 |
| --- | --- | --- |
| `tyme_seconds` | `DefaultChildLimitProvider().get_info(birth_time, jie)` | 按相差秒数折算，三天一岁，一天四个月，余量折到起运的时、分。 |
| `traditional_double_hours` | `LunarSect1ChildLimitProvider().get_info(birth_time, jie)` | 按两端日期和时辰的差折算，三天一岁、一个时辰十天。Tyme 处理两端的时辰及借日，非简单的总秒数除以两小时。 |

Tyme 另有 Lunar 按分钟、元亨利贞兼容两种折算器。以后需对齐相应软件时，可沿用同一参数扩充值。当前两个取值都返回 Tyme 的 `ChildLimitInfo`，直接读取其起运终点及折算出的年、月、日、时、分。以第 2 节的男命为例，阳年顺行，取下一节惊蛰。直接调用两个 provider 得到的起运时刻分别是 **2036-01-02 16:05** 和 **2036-01-04 04:05**（固定 UTC+08:00）。

**divicast 负责选节与装配。** 年月柱与起运共用 Tyme 对出生瞬间的节气归属。以 `birth_time.get_term()` 为起点，返回中气就先退一项至节，再按年干阴阳与性别决定方向：阳男阴女取该节之后的下一节，阴男阳女取该节本身。两种折算器使用同一个选节结果。通常交节当秒 Tyme 已认定新节，此时逆行间隔为零。历史窗口若仍返回旧节气，继续按该返回值取节，即使得到的“下一节”与出生时刻重合或早于出生时刻，也将两端原值交给 provider 折算。项目接受由此造成的起运偏差。1898 年白露的男女两项兼容基线及与精确交节取法的差距见[历史交节与起运](known_issues.md#历史交节延迟影响月柱和起运选节)。

**逐盘选择的限制在 `ChildLimit` 构造。** 它仅接收一个公历时刻和性别，会重算四柱，并读取类属性 `ChildLimit.provider`。给某个请求换这个类属性会影响同进程的其他命盘。新路径持有“最终四柱、顺逆、选中的节、ChildLimitInfo”四项结果，直接调用上表实例。后续排运按公开的 `SixtyCycle.next()`、`SixtyCycleYear.from_year()` 与现有输出模型装配，不修改 Tyme 全局 provider 或私有字段。

为与现有输出对齐，以出生和起运终点在 Tyme 钟面上的公历年份差加一作为首运年龄；首步大运从出生月柱按顺逆走一位，每步十年；每一流年对应的小运从出生**最终时柱**按该流年的年龄顺推或逆推。输出中的 `start_age` 是上述大运年龄，折算出的“几岁几月几天起运”另取 `ChildLimitInfo`。十步大运明细和按目标年找小运共用同一组计算结果，覆盖当前 `get_start_decade_fortune()` 的两处消费者。

**交运时刻、大运表年份和目标流年的用法。** 判断是否已经交首运，在同一时间基准上比较目标时刻与 `ChildLimitInfo.get_end_time()`（含当秒，对外展示为 `luck_cycles.start_date`）。`major_cycles[].year_range` 与 `annual_details[].gregorian_year` 是大运表的公历年编号，表内年柱和小运按该行编号取。`target_flow.year_pillar` 按目标时刻是否已过立春定年，`target_flow.minor_pillar` 用这个流年查小运。

以本节 2026 年男命的按秒法为例，首运表标为 2036–2045，首行是 2036 丙辰、小运丁丑。2036-01-02 16:04:59 尚未交首运，16:05:00 已交，两刻的目标流年均为乙卯、小运丙子。目标流年与小运到 2036-02-04 14:19:57 立春才转为丙辰、丁丑。用 `year_range` 做年份筛选会同时选中交运前一秒和交运当秒。[一月交运边界回归](../tests/test_birth_luck_contract.py)

两个新工厂均按本盘规则实例化折算器。归一化工厂将传入钟面直接交给 Tyme，与出生地工厂共用选节、折算和排运逻辑。旧入口保留既有 `ChildLimit` 路径，其临时设置 `LunarHour.provider` 的并发限制见[已知问题](known_issues.md)。

## 4. 标准输出与目标时间

`to_standard_format(chart, target_dt)` 保留原来的两个必填参数。`plain_draw_chart(chart, target_dt=None)` 仍可省略目标时间。按建盘入口决定解释方式：

| 调用场景 | 目标时间规则 |
| --- | --- |
| 旧入口或归一化工厂建盘 | 继续接受已归一化的 naive 目标时间，拒绝 aware 时间。终端默认取原出生输入。 |
| 出生地工厂建盘 | `target_dt` 传带偏移的瞬间，可直接给 UTC。复用出生输入的 aware 时间有效性检查。按出生地时区、经度及所选模式计算该目标瞬间的日时柱，重新求该日均时差。若传 naive 则报错，提示指定偏移。终端默认取已解析的出生瞬间。 |

出生地工厂命盘的目标年、月柱和用于选取流年、小运、十二流月列表的年份一律从目标瞬间的 UTC+08:00 历法时刻取得；流月表的月首日期和农历目标日期仍用 Tyme 中国历日。目标十神按出生盘最终日主推导。目标与出生取同一瞬间时，四柱必须相同。

输出采用增量扩展：

- 原有 `gregorian_birth`、`target_datetime` 的类型仍为 `datetime`。出生地工厂返回对应瞬间在出生地时区的 aware 时间，归一化工厂和旧入口保留传入的 naive 值。`birth_term_time` 与 `luck_cycles.start_date` 沿用 Tyme 的格式；出生地工厂中两者均为固定 UTC+08:00。终端展示标出这些时间的基准。
- 只有出生地工厂在 `personal_info.time_context` 和 `target_flow.time_context` 各输出本次解析结果：`timezone`、带偏移的 `civil_datetime`、`instant_utc`、`day_hour_basis`、`pillar_clock`（用于日时柱的无时区钟面）以及适用的 `longitude`、`equation_of_time_seconds`。UTC 瞬间与时区名共同消除回拨歧义。旧记录缺少这些字段时仍可读取。
- 历史时区的 UTC 偏移若含秒，JSON 中的 `gregorian_birth`、`target_datetime` 和相应的 `civil_datetime` 用等价的 UTC 时间表示。例如上海的 `1898-09-07 22:59:30+08:05:43` 写为 `1898-09-07T14:53:47Z`。标准模型读回时按该段 `time_context.instant_utc` 和 IANA 时区恢复当地钟面。先前写出的分钟偏移截断记录也可凭这两个字段恢复。整分钟偏移以及无时区输入沿用原 JSON 格式。
- 两个新工厂都将 `rules.day_rollover` 映射为现有输出字段 `zi_hour` 的对应旧标识，关闭的命宫、命卦在输出规则字典中记为字符串 `disabled`。`natal_chart.calc_rules["luck_start_method"]` 返回实际执行的取值；`luck_cycles.start_offset` 为含五个整数的对象（`years`、`months`、`days`、`hours`、`minutes`），取自 provider。旧入口维持原字典内容。Pydantic 新字段均为可选；序列化旧模式时只省略新增空字段，原有空字段维持既有序列化行为。JSON Schema 会新增可选属性，应在版本说明中列明。

## 5. 实施与验收

1. **先交付逐盘起运。** 以[起运契约测试](../tests/test_birth_luck_contract.py)锁定旧入口基线。归一化工厂接入不可变规则、两个折算器及全部排运消费者时，复用 1898 年男女选节与 2036 年一月交运的断言，并验证规则取值、日界映射和参数报错。对同一公历时间显式选 `tyme_seconds`，与原默认环境的 `start_age`、`start_date`、方向、十步大运、每年小运逐项相等；另用第 3 节样例验证传统法的交运终点。凡引入可选输出字段，分别用不传参数的 `model_dump()` 和 `model_dump_json()` 验收旧盘：新增的 `time_context`、`start_offset` 整键缺席，原有值为 null 的键仍存在。日期变更线用例随第 3 步验收。
2. **再交付出生地民用时间。** 以同一 UTC 瞬间的上海、东京、纽约输入核对年月柱；以当地日期核对日柱和时柱。纽约 2024-11-03 01:30 两个 fold 相差一小时，2024-03-10 02:30 应拒绝。覆盖 UTC+05:45 等非整点偏移、当地跨年、目标时刻跨立春，以及旧入口原本拒绝的 aware 输入。时区数据库在历史年份的信息完整度取决于其数据源。
3. **接入可选真太阳时。** 用第 2 节的交节样例、经度东西两侧、UTC 换算跨午夜、太阳时跨 23:00/00:00 的案例验证四柱。均时差独立对照权威星历的太阳中天或视赤经，记录样本范围和最大秒差；临界样本同时检查时钟换算误差与换柱规则。对同一瞬间改变经度时，起运节令、折算终点与年月柱应相同，小运可随最终时柱改变。
4. **发布前回归。** 比较旧入口的完整序列化快照、第三个字典的位置与关键字传参、两种子时规则及已有 72 例；核对两条弃用路径分别只发一次告警、新路径不发告警。在默认 Tyme 环境下，将两种日界和两种命宫算法的旧调用逐项迁移到归一化工厂，对照既有计算字段；复跑全部四柱组合与历史交节审计，核对已接受的差异清单。出生地工厂在固定东八区民用时间下与等价旧输入比较所有既有计算字段。混合并发执行不同时间模式、起运算法和子时规则，结果应与逐盘串行一致。单独验证显式默认算法与传统算法跨公历年起运时的小运和大运年份。

实现改动主要位于 [命盘构造](../src/divicast/birth_chart/birth.py)、[排运及目标流时输出](../src/divicast/birth_chart/output.py)，出生地时间解析单独放在八字模块内。六爻及共享四柱函数沿用现有接口；旺衰、格局、喜忌等分析规则不属于本提案。
