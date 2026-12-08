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

# 创建一个六爻卦象
d = DivinatorySymbol.create()

# 输出文本排版格式的卦象
rich_draw_divination(d)

# 输出卦象标准化json格式
print(to_standard_format(d).model_dump_json(exclude_none=True))
```

从 0.2.4 起，新调用推荐使用标准爻值，顺序为初爻到上爻：

```python
from datetime import datetime

d = DivinatorySymbol.create(
    now=datetime(2026, 2, 4, 4, 30, 0),
    line_values=[6, 7, 8, 9, 6, 7],
    calc_rules={"zi_hour": "default_next_day"},
)
# 同一盘的传统铜钱字面计数：
d = DivinatorySymbol.create(
    now=datetime(2026, 2, 4, 4, 30, 0),
    coin_counts=[3, 2, 1, 0, 3, 2], coin_side="text",
)
```

`line_values` 中 6 老阴、7 少阳、8 少阴、9 老阳。`coin_side` 必须指定为 `text`
（字面）或 `back`（背面）；三种输入互斥。旧 `cnts` 和 JSON `yaogua` 仍保持原来的
0–3 编码，**不表示传统铜钱字面枚数**。空列表和非法输入会报错，只有未提供记录时才随机。
输出新增 `line_values`、`casting` 和 `calendar`，供 CLI、MCP 和 Python 调用统一消费。
详见[六爻模块说明](docs/sixline_module.md)。

### 八字

以下是一个简单的八字排盘示例：

更多用法请参考 examples/bazi_example.py。

```python
from datetime import datetime

from divicast.birth_chart.birth import BirthChart
from divicast.birth_chart.output import to_standard_format
from divicast.entities.misc import Gender

# 创建一个八字盘
chart = BirthChart.create(
    datetime(1990, 8, 15, 14, 30, 0),
    gender=Gender.Male,
)

# 输出八字及指定时间的运势信息
output = to_standard_format(chart, target_dt=datetime(2026, 3, 21, 12, 30))
print(output.model_dump_json(exclude_none=True))
```

领域符号、干支、四柱及 Python API 的调整见[领域对象与迁移说明](docs/domain_values.md)。
当前已确认的规则缺陷和后续改进项见[已知问题](docs/known_issues.md)。

### 用时间起卦（可选）

`DivinatorySymbol.from_meihua_time(now)` 按《梅花易数》年月日时法起一卦，
再按六爻规则排盘。`now` 是已换算为 UTC+08:00 的无时区时间；取农历年月日，
午夜换日期，23:00 进入子时，闰月按本月序号。原 `create(now=...)` 仍是随机
模拟三枚硬币，不会变成按时间起卦。详见[独立回归基准](tests/fixtures/sixline_reference.md#只给时间梅花年月日时法)。

## 时间约定

- 本库不处理时区、地点、真太阳时换算。
- 传入 `BirthChart.create()`、`to_standard_format()`、`DivinatorySymbol.create()` 的时间，必须是调用方已经归一化好的排盘时间。
- 当前只接受 `naive datetime`。如果传入带 `tzinfo` 的 aware `datetime`，库会直接拒绝。
- 六爻 `DivinatorySymbol.create()` 省略 `now` 时读取当前北京时间（UTC+08:00），在 JSON 中标为 `calendar.time_basis="system_clock_utc8"`。显式传入的时间标为 `caller_normalized_naive`。
- 如果你的业务口径是“当地真太阳时排盘”，请先在调用方完成转换，再把转换后的 `naive datetime` 传入本库。
- 六爻和共享四柱函数完整保留分秒，默认立春换年、十二节换月、23 点换日；
  `calc_rules={"zi_hour": "lunar_sect2_day_same"}` 可选择 Tyme 流派 2 的日界，
  不依赖全局 provider。八字现有默认流派不变。
- 六爻与八字共用北京时间（UTC+08:00）的交节时刻。1972–2052 年采用随包的 JPL DE421 星历表，
  太阳地心视黄经达到交节角度的首个整秒即换柱。其他年份采用 Tyme。六爻的 `calendar.solar_terms`
  和八字的 `natal_chart.calc_rules.solar_terms` 标明来源。若要用当地钟表时间判断是否已交节，须先换算到 UTC+08:00。[星历与回归基准](tests/fixtures/sixline_reference.md#de421-solar-terms)

如有问题或建议，欢迎提交 issue 或 PR
