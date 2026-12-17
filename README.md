# 玄学排盘库 [![CI](https://github.com/wangsquirrel/divicast/actions/workflows/ci.yml/badge.svg)](https://github.com/wangsquirrel/divicast/actions/workflows/ci.yml) [![License](https://img.shields.io/badge/license-MIT-4EB1BA.svg?style=flat-square)](https://github.com/wangsquirrel/divicast/blob/main/LICENSE)

本库用于六爻排盘（六爻预测）和八字排盘（八字预测），提供了基础的六爻、八字相关实体、符号、五行、天干地支等数据结构和推演逻辑，适合用于命理、易学、占卜等相关应用的开发。致力于面向未来，面向AI

## 功能简介

### 六爻排盘
- 支持六爻排盘的基本流程
- 内置天干、地支、五行、六神、卦象等基础数据
- 提供六爻相关实体和符号的操作

### 八字排盘
- 支持八字排盘的基本流程
- 提供格局、大运、流年、神煞等分析功能
- 内置十神、纳音、十二长生等基础数据

## 安装

```bash
pip install divicast
```

或直接克隆仓库：
```
git clone https://github.com/wangsquirrel/divicast.git
cd divicast
pip install .
```

## 快速上手

以下是一个简单的六爻排盘示例：

更多用法请参考 examples/sixline_example.py。

```python
from divicast.sixline import DivinatorySymbol, rich_draw_divination, to_standard_format

# 模拟摇三枚铜钱，共摇六次
d = DivinatorySymbol.cast_random()

# 输出文本排版格式的卦象
rich_draw_divination(d)

# 输出卦象标准化json格式
print(to_standard_format(d).model_dump_json(exclude_none=True))
```

手动录入时，可用标准爻值或铜钱计数。两者都从初爻排到上爻。

```python
from datetime import datetime

from divicast.sixline import DivinatorySymbol

d = DivinatorySymbol.from_line_values(
    [6, 7, 8, 9, 6, 7],
    now=datetime(2026, 2, 4, 4, 30, 0),
    calc_rules={"zi_hour": "default_next_day"},
)
# 同一盘也可以用传统铜钱的字面枚数录入
d = DivinatorySymbol.from_coin_counts(
    [3, 2, 1, 0, 3, 2], coin_side="text",
    now=datetime(2026, 2, 4, 4, 30, 0),
)
```

`line_values` 中 6 老阴、7 少阳、8 少阴、9 老阳。`coin_side` 必须指定为 `"text"`
（字面）或 `"back"`（背面）。两个手动入口都要求六个有效整数。

`DivinatorySymbol.create(...)` 已标记为弃用，仍接受原有参数，调用时发出 `DeprecationWarning`。
旧 `cnts` 和 JSON `yaogua` 的 0–3 依次表示老阴、少阳、少阴、老阳。要把旧编码转为标准爻值，每项加 6 即可。
输出包含 `line_values`、`casting` 和 `calendar`，供 CLI、MCP 和 Python 调用统一消费。
详见[六爻模块说明](docs/sixline_module.md)。

### 八字

Python 调用方可以分别读取原局、运程和目标时间，不需要先序列化整张命盘。两个工厂都支持这三个入口。

```python
from datetime import datetime
from divicast.birth_chart import BirthChart, BirthChartRules, Gender, LuckStartMethod

chart = BirthChart.from_normalized_time(
    datetime(1990, 8, 15, 14, 30), Gender.Male,
    rules=BirthChartRules(luck_start_method=LuckStartMethod.TYME_SECONDS),
)
print(chart.natal.pillars, chart.natal.month.main_stem.ten_god)
print(chart.luck.selected_jie.name, chart.luck.start_at)
flow = chart.at(datetime(2025, 3, 4, 12))
if flow.major_cycle:
    print(flow.major_cycle.pillar, flow.year, flow.month)
```

详见[排盘数据与 Python 接口](docs/bazi_chart_api.md)和[完整示例](examples/bazi_chart_api.py)。无参数的 `chart.report()` 返回出生、规则和原局。可用 `chart.natal.month.to_dict(include={"ganzhi", "ten_god"})` 选择字段。

出生记录使用当地民用时间时，传记录所在的 IANA 时区。出生地工厂按出生瞬间判交节，按民用钟面或当地真太阳时定日时柱。

```python
from datetime import UTC, datetime
from divicast.birth_chart import BirthChart, BirthChartRules, Gender

chart = BirthChart.from_local_time(
    datetime(1990, 8, 15, 14, 30), Gender.Male, timezone="Asia/Shanghai",
    rules=BirthChartRules(luck_start_method="traditional_double_hours"),
)
report = chart.report(datetime(2026, 3, 21, 4, 30, tzinfo=UTC), cycle_count=3, flow_year=2026)
print(report.to_json(indent=2))
```

使用真太阳时请安装 `pip install "divicast[solar-time]"`，并传入 `day_hour_basis="apparent_solar"` 及出生地经度 `longitude`（东正西负）。已有归一化钟面的业务使用 `BirthChart.from_normalized_time(dt, gender)`，时间与目标时间均为 naive。时间与选节见[出生地时间与起运](docs/bazi_time_and_luck_design.md)。

**八字报告 1.0 是破坏性变更。** 原构造函数、`BirthChart.create()`、`to_standard_format()` 和旧 JSON 字段已移除。使用两个工厂和 `chart.report()`。见[字段迁移](docs/bazi_chart_api.md#7-与旧版的差异)、[JSON Schema](src/divicast/birth_chart/schema.json)和[完整报告示例](examples/bazi_example.py)。六爻接口不受影响。

领域符号、干支、四柱及 Python API 的调整见[领域对象与迁移说明](docs/domain_values.md)。
当前已确认的规则缺陷和后续改进项见[已知问题](docs/known_issues.md)。

### 用时间起卦（可选）

`DivinatorySymbol.from_meihua_time(now)` 按《梅花易数》年月日时法起一卦，
再按六爻规则排盘。`now` 是已换算为 UTC+08:00 的无时区时间；取农历年月日，
午夜换日期，23:00 进入子时，闰月按本月序号。原 `create(now=...)` 仍是随机
模拟三枚硬币，不会变成按时间起卦。详见[独立回归基准](tests/fixtures/sixline_reference.md#只给时间梅花年月日时法)。

## 时间约定

- 六爻和共享四柱函数接收调用方已归一化的无时区时间。八字按上文两个工厂各自的输入约定处理。
- 六爻随机起卦和手动起卦省略 `now` 时读取当前北京时间（UTC+08:00），在 JSON 中标为 `calendar.time_basis="system_clock_utc8"`。显式传入的时间标为 `caller_normalized_naive`。
- 六爻和共享四柱函数完整保留分秒，默认立春换年、十二节换月、23 点换日；
  `calc_rules={"zi_hour": "lunar_sect2_day_same"}` 可选择 Tyme 流派 2 的日界，
  不依赖全局 provider。八字现有默认流派不变。
- 公农历转换、时支、四柱、交节和干支年月统一取自 `tyme4py`。六爻、梅花起卦和八字共用这套历法。
  交节采用北京时间（UTC+08:00）。若要用当地钟表时间判断是否已交节，须先换算到 UTC+08:00。
  Tyme 1.5.1 的 2026 年十二节与 JPL DE421 的整秒对照见[交节核验记录](tests/fixtures/sixline_reference.md#de421-solar-terms)。

如有问题或建议，欢迎提交 issue 或 PR
