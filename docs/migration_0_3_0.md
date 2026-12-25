# 从 divicast 0.2.x 升级到 0.3.0

0.3.0 调整了建盘入口和报告结构。八字、六爻新报告的 `schema_version` 都为 `"1.0"`，`library_version` 使用安装包版本。两种报告各有独立的 Schema。保存报告时应同时保留所属术数，读取时用普通 JSON 工具即可。

## 升级前检查

应用如果依赖旧八字接口，请先将依赖限定在 `divicast>=0.2.4,<0.3.0`。即使应用只使用六爻，在模块顶层导入旧八字类型也会导致启动失败。完成以下迁移后，在隔离环境里安装新版并实际运行应用入口，核对起盘、报告导出和已有存档的读取结果。

## 八字

| 0.2.x | 0.3.0 |
|---|---|
| `BirthChart.create(dt, gender)` 或直接构造 | 已归一化的无时区时间用 `BirthChart.from_normalized_time(dt, gender)`，出生地钟表时间用 `BirthChart.from_local_time(dt, gender, timezone=...)` |
| `StandardBirthChartOutput` | 从 `divicast.birth_chart` 导入 `BirthChartReport` |
| `to_standard_format(chart, target_dt=dt)` | `chart.report(target_dt=dt)`。需要大运表、全年或评分时分别传 `cycle_count`、`flow_year` 或 `include_analysis=True` |
| 解析旧报告字段 | 按[字段迁移表](bazi_chart_api.md#7-与旧版的差异)更新取值路径 |

默认报告包含出生记录、规则和原局。启发式评分现在以精确权重进行比较，旧结果中由浮点尾差决定的同分排序可能改变。候选格局随附命中的规则依据。规则、顺序和适用范围见[八字模块说明](bazi_module.md#启发式分析)。

## 六爻

| 原用法 | 建议用法 |
|---|---|
| `DivinatorySymbol.create(cnts=...)` | 旧码各加 6 后交给 `from_line_values()`。有真实铜钱计数时使用 `from_coin_counts(..., coin_side="text")` 或 `"back"` |
| 随机三钱 | `DivinatorySymbol.cast_random()` |
| `to_standard_format(chart)` | 新报告用 `chart.report()`。旧接口仍返回 `StandardDivinatorySymbolOutput` |
| `sixline/schema.json` 校验历史存档 | 改为 `sixline/legacy_schema.json`。原路径用于六爻报告 1.0 |

起卦记录、月日古例、六个爻位与实际动化的组织方式见[六爻报告](sixline_module.md#六爻报告-10)。两种术数的报告都支持 `to_dict()`、`to_json()` 及嵌套字段选择，详见[示例](../examples/README.md)。
