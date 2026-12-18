# Divicast 示例

使用 Python 3.12 或更高版本，在仓库根目录运行。每个脚本都可以单独复制使用。

| 想做什么 | 八字 | 六爻 |
| --- | --- | --- |
| 起盘、查询 | [查月柱和神煞，比较交运前后一秒](bazi_chart_api.py) | [用时间和铜钱起卦，再查古例的动爻、伏神和用神](sixline_chart_api.py) |
| 导出 JSON | [组合原局、大运、时点、流年和可选评分](bazi_example.py) | [导出完整时间和六次铜钱记录对应的标准盘](sixline_example.py) |

```bash
uv run python examples/bazi_chart_api.py
uv run python examples/sixline_chart_api.py

# 两个导出示例都只输出一份 JSON。可直接保存，之后用普通 JSON 工具查看。
uv run python examples/bazi_example.py > bazi.json
uv run python examples/sixline_example.py > sixline.json
```

## 换成自己的输入

- **八字**　已换算好排盘时间时用 `BirthChart.from_normalized_time()`。手上是出生地钟表时间时用 `BirthChart.from_local_time(dt, gender, timezone="Asia/Shanghai")`。日界等选项见 [BirthChartRules](../docs/bazi_chart_api.md#4-逐盘规则)。
- **六爻**　铜钱记录用 `from_coin_counts()`，标准爻值用 `from_line_values()`，本卦加动位用 `from_hexagram()`，本变卦对用 `from_hexagrams()`。报数、时间起卦、随机三钱和蓍草模拟见[起卦方法表](../docs/sixline_module.md#起卦)。

## 在程序里取数据

八字用 `chart.report().to_dict()` 取默认报告，也可以直接从一柱、一年或一步大运导出所需字段。六爻用 `to_standard_format(chart).model_dump(mode="json")` 取既有标准报告。只有月支和日柱的古例没有完整时间和四柱，直接查询 Python 对象即可。
