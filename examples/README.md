# Divicast 示例

使用 Python 3.12 或更高版本，在仓库根目录运行。每个脚本都可以单独复制使用。

| 想做什么 | 八字 | 六爻 |
| --- | --- | --- |
| 起盘、查询 | [查月柱和神煞，比较交运前后一秒](bazi_chart_api.py) | [用时间和铜钱起卦，再查古例的动爻、伏神和用神](sixline_chart_api.py) |
| 导出 JSON | [组合原局、大运、时点和流年](bazi_example.py) | [导出完整时间和六次铜钱记录对应的标准盘](sixline_example.py) |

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

两种排盘都用 `chart.report().to_dict()` 取整盘字典，用 `chart.report().to_json()` 保存 JSON。单柱、单爻和关系也能直接导出，例如 `chart.line(2).origin.to_dict(include={"ganzhi", "relative"})`。

八字导出示例默认省略评分。需要参考本库筛选的格局时，可单独读取 `chart.heuristic_analysis.geju`。如需把整组启发式分析放入报告，传入 `include_analysis=True`。

六爻的月日古例也能导出，未记载的时间和柱保留为 `null`。已选好用神时可用 `chart.report(yongshen=hit)` 记录命中的具体爻，见[六爻示例](sixline_chart_api.py)。
