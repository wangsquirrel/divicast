# 玄学排盘库 [![CI](https://github.com/wangsquirrel/divicast/actions/workflows/ci.yml/badge.svg)](https://github.com/wangsquirrel/divicast/actions/workflows/ci.yml) [![License](https://img.shields.io/badge/license-MIT-4EB1BA.svg?style=flat-square)](https://github.com/wangsquirrel/divicast/blob/main/LICENSE)

Divicast 是面向 Python 3.12 及以上版本的八字、六爻排盘库。调用方可以逐盘选择规则、直接查询排盘结果，或导出带版本的 JSON 报告。

**从 0.2.x 升级**时，先阅读 [0.3.0 迁移说明](https://github.com/wangsquirrel/divicast/blob/main/docs/migration_0_3_0.md)。八字移除了旧构造和导出入口，六爻保留旧报告接口，历史存档的 Schema 文件名有调整。

## 功能简介

### 六爻排盘
- 支持手动爻值、铜钱、蓍草模拟、指定本变卦或动位、报数、农历梅花与公历数字起卦
- 内置天干、地支、五行、六神、卦象等基础数据
- 提供月日关系、旬空、飞伏、实际动化、进退、反伏吟、神煞和卦身落位

### 八字排盘
- 支持八字排盘的基本流程
- 提供格局、大运、流年、神煞等分析功能
- 内置十神、纳音、十二长生等基础数据

## 安装

```bash
pip install divicast
```

如需使用当前仓库中的接口，可直接从源码安装。

```bash
git clone https://github.com/wangsquirrel/divicast.git
cd divicast
pip install .
```

## 快速上手

[示例导览](examples/README.md)按八字、六爻分别演示 Python 查询和完整 JSON 导出。以下接口以当前仓库为准。两种排盘都用 `chart.report()` 取得报告，用 `.to_dict()` 或 `.to_json()` 导出。保存的 JSON 可直接查看，无需重新排盘。

### 六爻

以下示例模拟三枚铜钱起卦，显示整盘并导出 JSON。

```python
from divicast.sixline import DivinatorySymbol, rich_draw_divination

# 模拟摇三枚铜钱，共摇六次
chart = DivinatorySymbol.cast_random()

# 输出文本排版格式的卦象
rich_draw_divination(chart)

# 报告包含本次随机所得的六个爻值
print(chart.report().to_json(indent=2))
```

手动录入时，可用标准爻值或铜钱计数。两者都从初爻排到上爻。

```python
from datetime import datetime

from divicast.sixline import DivinatorySymbol, SixLineRules

chart = DivinatorySymbol.from_line_values(
    [6, 7, 8, 9, 6, 7],
    now=datetime(2026, 2, 4, 4, 30, 0),
    rules=SixLineRules(day_rollover="23:00"),
)
# 同一盘也可以用传统铜钱的字面枚数录入
chart = DivinatorySymbol.from_coin_counts(
    [3, 2, 1, 0, 3, 2], coin_side="text",
    now=datetime(2026, 2, 4, 4, 30, 0),
)
```

`line_values` 中 6 老阴、7 少阳、8 少阴、9 老阳。`coin_side` 必须指定为 `"text"`
（字面）或 `"back"`（背面）。两个手动入口都要求六个有效整数。

`DivinatorySymbol.create(...)` 已标记为弃用，仍接受原有参数，调用时发出 `DeprecationWarning`。
旧 `cnts` 和 JSON `yaogua` 的 0–3 依次表示老阴、少阳、少阴、老阳。要把旧编码转为标准爻值，每项加 6 即可。

复核只给月建、日柱和卦名的古例时，可以直接查询卦爻。以下两条妻财分别来自本宫伏神和实际化爻。

```python
from divicast.sixline import DivinatorySymbol, MonthDay

chart = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=MonthDay("卯", "丙辰"))
print(chart.line(2).origin.fushen.ganzhi)  # 甲寅
print(chart.changes[0].transformed.ganzhi)  # 己卯
print(chart.line(2).origin.to_dict(include={"ganzhi", "relative"}))
report = chart.report(yongshen=chart.changes[0].transformed)
print(report.to_dict(include={"moving_positions", "yongshen"}))
```

月日古例也可导出。未知时间和柱保留为 `null`，省略 `yongshen` 参数时报告不含用神章节。见[六爻报告与字段选择](docs/sixline_module.md#六爻报告-10)、[JSON Schema](src/divicast/sixline/schema.json)和[完整导出示例](examples/sixline_example.py)。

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

**八字报告 1.0 是破坏性变更。** 原构造函数、`BirthChart.create()`、八字的 `to_standard_format()` 和旧 JSON 字段已移除。使用两个工厂和 `chart.report()`。见[字段迁移](docs/bazi_chart_api.md#7-与旧版的差异)、[JSON Schema](src/divicast/birth_chart/schema.json)和[完整报告示例](examples/bazi_example.py)。

领域符号、干支、四柱及 Python API 的调整见[领域对象与迁移说明](docs/domain_values.md)。
当前已确认的规则缺陷和后续改进项见[已知问题](docs/known_issues.md)。

## 时间约定

- 六爻直接传入 `now=datetime(...)` 时使用归一化无时区时间。需要时区和真太阳时可传 `now=TimeContext.from_local_time(dt, timezone="Asia/Shanghai")`。六爻省略 `now` 时默认使用当前北京时间，月日古例无须时钟。
- 六爻默认 23 点换日，八字默认零点换日。六爻可以用 `rules=SixLineRules(day_rollover="00:00")` 改变日界，两种术数均独立选择历法规则。
- 六爻 `from_meihua_time` 用东八区农历年月日时起卦，`from_gregorian_time` 按公历钟面数字起卦。两者都须明确传入时间。只传时间给旧入口 `create` 仍然是随机模拟三枚铜钱。
- 年月柱按东八区交节瞬间切换。Tyme 1.5.1 的 2026 年十二节与 JPL DE421 的整秒对照见[交节核验记录](tests/fixtures/sixline_reference.md#de421-solar-terms)。历史交节和远期农历差异见[已知问题](docs/known_issues.md)。
