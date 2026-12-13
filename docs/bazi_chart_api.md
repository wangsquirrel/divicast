# 八字排盘数据与 Python 接口

## 使用边界

通用入口在 `divicast.birth_chart`。一个出生盘保存一套生效规则，原局、排运、流时查询共用它。原有 `BirthChart.pillars`、各柱 `ZhuInfo`、`chart_analysis` 和标准输出继续保留。下列读取入口不依赖标准输出模型，不需要读私有变量，也不要求调用者导入 Tyme。

```python
from datetime import datetime
from divicast.birth_chart import BirthChart, BirthChartRules, Gender, LuckStartMethod, MonthCommanderMethod

chart = BirthChart.from_normalized_time(
    datetime(2024, 3, 6, 4, 30), Gender.Male,
    rules=BirthChartRules(
        luck_start_method=LuckStartMethod.TYME_SECONDS,
        month_commander=MonthCommanderMethod.SAN_MING_TONG_HUI,
    ),
)
natal = chart.natal
luck = chart.luck
flow = chart.at(datetime(2034, 1, 2, 12))

print(natal.pillars)                              # 甲辰 丁卯 己巳 丙寅
print(natal.month.main_stem.stem)                # 乙
print(luck.selected_jie.name, luck.start_at)     # 清明 2033-12-28 21:04:00
if flow.major_cycle:
    print(flow.major_cycle.number, flow.major_cycle.pillar)  # 1 戊辰
```

| 读取入口 | 覆盖范围 |
| --- | --- |
| `chart.natal` | 出生信息、原局四柱明细、节月与司令、五行统计、藏干位置、神煞及查法、旬空与关系 |
| `chart.luck` | 顺逆、起运选节及间隔、交首运时刻、童限、分步大运、流年和流月 |
| `chart.at(target_dt)` | 目标时刻的流年、流月、流日、流时、小运、所处阶段、当前与下一步大运、涉及岁运的关系 |
| `to_standard_format(chart, target_dt)` | 原有序列化入口。保留参数、JSON Schema、字段含义和默认结果。新增明细通过 Python 读取，Schema 和展示布局另行设计。 |

[完整示例](../examples/bazi_chart_api.py)和[消费端类型检查](../tests/typecheck/birth_chart.py)只从公开模块导入。新结果为冻结的 Python 数据类，集合为元组。可直接比较 `SixtyJiazi`、`Tiangan`、`Dizhi` 等领域值，展示时再取 `str()`。公共名称以 [birth_chart.__all__](../src/divicast/birth_chart/__init__.py) 为准。原有 Pydantic 模型仍从 `divicast.birth_chart.output` 导入。两处的 `MajorCycle`、`FlowMonth` 和 `HiddenStem` 分属领域值和旧报告模型，导入时请明确模块。

## 一、读取哪些数据

### 原局与单柱

`chart.natal` 和 `chart.luck` 是只读属性，各自首次访问时计算并缓存。`chart.natal` 返回 `NatalDetails`。只查原局不会创建大运列表。新旧工厂仍按原有契约完成基础装配及启发式分析。

| 属性 | 含义 |
| --- | --- |
| `birth_datetime`、`time_context`、`lunar_date`、`gender`、`zodiac`、`constellation` | 输入对应的公历钟面、时间上下文、农历和基础资料。归一化盘的上下文为空。生肖随年柱，星座按民用日期。 |
| `pillars`、`day_master` | 共用的 `FourPillars` 和日主天干 |
| `year`、`month`、`day`、`hour` | 每柱都是 `PillarDetails`。大运、流年、流月、流日、流时和小运也使用该类型。 |
| `taiyuan`、`taixi`、`shengong`、`minggong`、`minggua` | 前三者为干支。默认命宫为干支，简化命宫为地支，命卦为八卦。关闭命宫或命卦时返回 `None`，旧报告仍以空字符串表示。 |
| `solar_month` | 月令起点 `start`、下一节 `end`、当前节气 `current_term` 均含名称和时刻。另有 `elapsed`、`remaining`、可选 `commander` 和当季旺行 `dominant_element`。 |
| `elements` | 每个五行各一行。分别统计明干、地支、藏干；`visible` 为前两项之和。四干四支合计 8。季节状态见 `state`。 |
| `roots`、`exposures` | 每一处同五行的明干与藏干匹配，记录干位、支位和藏干。用 `exact` 区分同字与异字。`exposures` 只取同字，包含日干。 |
| `shensha`、`void_hits` | 每条 `ShenshaHit` 记录星名 `star`、命中柱 `target`、参照柱 `sources`、所查依据 `basis` 与命中内容 `matched`。同星可以有多条来源。`void_hits` 只筛选空亡命中。 |
| `relations` | 原局的干支组合，详见下文 |

单柱的 `ganzhi` 是 `SixtyJiazi`。例如原局月柱用 `chart.natal.month.ganzhi`，第一步大运用 `chart.luck.major_cycle(1).pillar.ganzhi`。旧报告的 `pillar` 仍为字符串。

`gan`、`zhi` 是天干、地支，`ten_god` 为天干相对原局日主的十神。日干对自身仍为比肩。`hidden_stems` 中每个藏干都有天干、角色和十神，`main_stem` 为本气。另提供 `nayin`、`xun`、`xun_void`、`day_master_stage`（星运）、`self_stage`（自坐）。本柱旬空与按年柱、日柱查出的空亡命中分开读取。

### 排运与流时

`chart.luck` 返回 `LuckTimeline`，`forward` 表示顺逆。首运信息包括 `selected_jie`、`start_offset`、`start_at` 和 `start_age`，分别表示起运取节、折算间隔、实际交运时刻和表龄。表龄为公历年编号减历法钟面上的出生公历年再加一。

| 调用 | 返回与边界 |
| --- | --- |
| `luck.major_cycle(number)` | 第几步大运，从 1 起。含运柱、起止时刻及旧表的年份与年龄编号。 |
| `luck.major_cycles(count=10)` | 从首步起的指定步数，步数为正整数。按时刻查当前大运不受默认十步限制。 |
| `luck.childhood_years()` | 逐段返回 `annual` 和真实的 `start_at`、`end_at`。出生即交运时为空元组。 |
| `luck.annual(year)` | 查询指定立春年份的年柱、小运和表龄。最早可查 `luck.birth_flow_year`。 |
| `luck.flow_months(year)` | 从指定年份立春开始的十二个流月。每月含 `pillar`、精确的 `start` 和 `end`，另有按 Tyme 历日取的 `calendar_start`。 |
| `chart.at(target_dt)` | 返回 `TargetFlowDetails`。除目标时间、历法信息、四柱及节月外，包括 `flow_year`、`minor`、`phase`、`major_cycle`、`next_major_cycle`。 |

`LuckPhase.BEFORE_BIRTH` 只查当时的历法和干支，无小运、大运和岁运关系。`CHILDHOOD` 时下一步是首运。`MAJOR` 时当前大运已生效。受 Python 日期范围限制，若最后一步的结束年份超过 9999，终点和下一步为 `None`。请求无法表示起点的运步会报错。旧报告继续保留目标小运距首运表年份不足 180 年的限制。

### 关系的参与范围

`flow.relations(through=PillarPosition.FLOW_MONTH)` 按原局 → 大运 → 流年 → 流月 → 流日 → 流时顺序选择计算范围，去掉纯原局事件。可将终点换成 `MAJOR`、`FLOW_YEAR`、`FLOW_DAY` 或 `FLOW_HOUR`。每个事件保留 `pattern`、`positions` 和同顺序的 `values`。例如问流年时只选至流年，避免把当月补齐的三合算进全年。

三合局仅有两支在场时，含子午卯酉中神记半合，缺中神记拱合，`missing_branch` 记录缺支。三支齐全时仅报三合。不同柱位即使同字也分别参与，`element` 只表示对应五行。[半合与拱合的取法](https://www.fateclick.com.tw/bazi/guanxi/banhe)

## 二、规则与兼容

新工厂接受不可变的 `BirthChartRules`。调用者可独立选择各项算法，只需传入想改变的选项。用 `BirthChartRules(**config)`、Pydantic 模型字段或 `TypeAdapter(BirthChartRules)` 读取部分配置和旧版四项配置时，缺省字段均取下表默认值。旧构造函数和 `create` 的参数、警告和迁移方式见[时间与起运方案](bazi_time_and_luck_design.md#旧调用及迁移)。

出生地工厂通过 `day_hour_basis` 选择时间基准，其余选项通过 `BirthChartRules(...)` 传入。构造时可用枚举或对应字符串，读回时启用的选项均为 `StrEnum`，可以用 `.value` 保存。例如 `chart.rules.day_rollover.value` 和出生地盘的 `chart.time_context.day_hour_basis.value`。显式关闭的选项为 `None`。无效值报 `ValueError`，拼错参数名报 `TypeError`。已弃用入口的 `rules` 保持为 `None`。旧报告序列化仍使用字符串。

| 参数及枚举 | 默认 | 可选取法和影响 |
| --- | --- | --- |
| `day_hour_basis` · `DayHourBasis` | `CIVIL` | `APPARENT_SOLAR` 要求经度和可选太阳时依赖。只按所选钟面排日时柱。 |
| `day_rollover` · `DayRollover` | `MIDNIGHT` | `ZI_HOUR` 在 23 点换日。两种规则晚子时均按次日日干起时。 |
| `luck_start_method` · `LuckStartMethod` | `TYME_SECONDS` | `LUNAR_MINUTES` 和 `TRADITIONAL_DOUBLE_HOURS`，影响起运间隔、交接时间、童限和当前大运。 |
| `minor_fortune` · `MinorFortuneMethod` | `CHILD_LIMIT` | `HOUR_PILLAR`、`FIXED_START`，详见下文。 |
| `minggong` · `MinggongMethod` | `EIGHTCHAR_OWN_SIGN` | `MONTH_HOUR_SIMPLE` 用农历月序和最终时支取地支。闰月沿用同名月的月序，例如二月和闰二月均取 2。也可关闭。 |
| `minggua` · `MingguaMethod` | `BAZHAI` | `BAZHAI_LICHUN` 用立春年替代农历年，沿用同一九宫算法。也可关闭。[立春年查法](https://knowyourbazi.com/zh-hans/bazhai/) |
| `taiyuan` · `TaiyuanMethod` | `MONTH_PILLAR` | 默认月干进一、月支进三。`BEFORE_300_DAYS` 从历法日期回退 300 个历日，保留原时分秒，取该时刻的节月柱。出生地盘以固定东八区计算。[《三命通会》卷二论胎元](https://zh.wikisource.org/wiki/三命通會/卷二) |
| `life_stage` · `LifeStageMethod` | `TEN_STEMS` | 默认十干阳顺阴逆，戊己随丙丁。`FIVE_ELEMENTS` 五行顺行，水土同生申。影响星运、自坐和读取星运的原有评分。禄神和日禄归时仍按十干临官。[水土同生申的记载](https://zh.wikisource.org/zh-hans/三命通會_(四庫全書本)/卷02) |
| `month_commander` · `MonthCommanderMethod` | `None` | `SAN_MING_TONG_HUI` 和 `ZI_PING_ZHEN_QUAN_PING_ZHU`。分日取法见下文。 |
| `season` · `SeasonMethod` | `FOUR_SEASONS` | 默认春木、夏火、秋金、冬水旺。`EARTH_LAST_18_DAYS` 在各季末 18 天改为土旺。旺行所生为相、生旺行为休、克旺行为囚、旺行所克为死。[《五行精纪》](https://zh.wikisource.org/zh-hans/五行精紀) |
| `tianyi` · `TianyiMethod` | `GENG_CHOU_WEI` | 庚干取丑未，`GENG_YIN_WU` 取寅午。年干与日干各自查四支。[《选择纪要》记录的两种口诀](https://zh.wikisource.org/zh-hans/選擇紀要/上編) |
| `sanqi` · `SanqiMethod` | `ORDERED_OR_REVERSED` | 保留顺逆隔柱取法，`CONSECUTIVE_FORWARD` 只取连续且顺排的三干。[三奇的顺逆差异](https://zh.wikisource.org/wiki/三命通會/卷三) |

小运均按立春换年。默认 `CHILD_LIMIT` 从时柱按表龄走，年初至立春之前出生的首个流年编号比出生公历年小一，故表龄为 0，取时柱本身。`HOUR_PILLAR` 从出生所属立春年计一岁，时柱顺逆走一位，每过一次立春再走一位。`FIXED_START` 在出生所属立春年男从丙寅顺行、女从壬申逆行。[《三命通会》卷二论小运](https://zh.wikisource.org/wiki/三命通會/卷二#论小运)记载了从时柱与固定干支起运两种取法。立春年编号是本库的边界约定。选项只改变小运，表龄字段不随之改动。

规则选择与结果相互独立时不绑定。例如选择立春年命卦不会改变农历日期。旧报告的 `calc_rules` 记录实际改变该报告内容的非默认算法。司令、季节状态只在新接口返回。暂不提供以整套流派命名的预设，不额外推导吉凶或合化结论。

## 三、计算边界

- 归一化工厂的输入和历法时刻均无时区。出生地工厂按固定东八区判断交节、排运，日时柱按所选钟面。生日和目标时刻保留当地时间。跨时区比较用实际瞬间，避免夏令时回拨把两个同名钟面合并。
- 节月按十二节划分，区间含起点、不含终点。`elapsed` 和 `remaining` 保留出生或查询时刻的微秒。交节时刻按 Tyme 的整秒值确定。分日规则从交节时刻起以 24 小时为一天，最后一段延至下次交节，遇短月截断。月支本气、分日司令和季节状态分别计算，司令不替换月支，也不自动参与启发式打分。
- 首次交运使用[起运折算](bazi_time_and_luck_design.md#3-起运折算及-tyme-的复用边界)的终点。零间隔从实际出生瞬间开始。旧报告的 `start_date` 仍只显示整秒。按实际时刻判断交接，原表公历年编号和表龄保留。
- 后续第 n 步从首运时刻直接加 10 × (n − 1) 个公历年。2 月 29 日落在平年时取 2 月末。周年落在 Tyme 历法缺失的 1582 年 10 月 5 至 14 日时，统一顺延至 10 月 15 日同一钟点。这两种调整只影响当次交接。直接向建盘或查询接口传入缺失历日仍会报错。
- 童限为出生至首次交运，按立春分段，两端裁剪。原局、运柱和各级流时的十神统一以原局日主为参照。原局各干和各支藏干之间保留同字及同五行异字的匹配，不推断根气强弱。
- 所有神煞先记录命中依据，再生成旧接口的去重名称。原局关系和岁运关系共用规则表。只标记组合，成化、吉凶、旺衰和格局等解盘取舍留在分析层。

### 历史日期

节气、司令和运程的时间边界使用 `CalendarTime`。通常返回 `datetime`。Tyme 按历史历法计算时，少数儒略历世纪闰日无法构造 Python `datetime`，例如 1000 年 2 月 29 日。此时返回 `JulianLeapTime`，用 `year`、`month`、`day` 和 `clock` 读取原历日和钟面。判断历法边界时不要自行替换成 2 月 28 日或 3 月 1 日。

归一化盘的 `chart.at()` 也接受无时区的 `JulianLeapTime`，可以直接用上述首运时刻回查。出生地盘的目标仍须为带偏移的 `datetime`。建盘工厂与 `to_standard_format()` 只接受原有的 `datetime` 输入，旧报告中交节和交运时间按原历法保留中文字符串。[历法与交运边界测试](../tests/test_birth_boundaries.py)

### 分日与月令本气

[《三命通会》卷二·论人元司事](https://zh.wikisource.org/wiki/三命通會/卷二#论人元司事)和[《子平真诠评注》分野表](https://sajumania.com/ebook/to01-04/to01-04-03.htm)采用不同段长。两者均按各自表中的月序和名称处理。遇到艮土、坤土，`commander.element` 为土，`stems` 留空。分野表申月开头的戊己土同时保留两个天干。司令可以与支中本气不同，甚至可能取到常规藏干表之外的天干。

例如归一化的 2024-02-16 12:00 为寅月，月支本气恒为甲。按第一个表取甲，按第二个表取丙。查当前段用 `solar_month.commander.start_at` 和 `end_at`。未选择算法时司令为 `None`。沿用项目[历史交节偏差](known_issues.md)的时刻若落在 Tyme 归属节月之外，`within_bounds` 为假，保留有符号的交节距离，司令也为空。日期型流月表仍按 Tyme 历日取月首，不能据此推断交节当天的时刻归属。

### 对外契约的验证

- [消费端测试](../tests/test_birth_chart_api.py)从公开入口覆盖起运切换、首运前小运、闰日交接、三种折算、两套分日表的所有区间、同一时点跨时区、旧报告回读和并发隔离。旧构造入口仍读取自定义的 `ChildLimit.provider`，由[起运契约测试](../tests/test_birth_luck_contract.py)验证不会写全局日界。
- [基础对照](../tests/test_birth_reference_tables.py)逐一核对天干十神、十二长生、藏干成员与本气、胎元胎息、命身宫和旬空。命宫按节月逆布后顺排生时至卯，身宫按节月顺布后逆排生时至酉，宫干按年干起月。参考[《渊海子平》](https://zh.wikisource.org/wiki/淵海子平大全)、[《三命通会》卷五](https://zh.wikisource.org/wiki/三命通會/卷五)及[身宫取法](https://xuebz.com/baike/gongwei/shen-gong)。
- [神煞测试](../tests/test_birth_shensha_audit.py)逐柱检查名称与来源，详见[输出集合与回归范围](bazi_output_coverage.md)。部分规则可由三合局、禄位、干支位移和旬空独立推导，其余采用对照表。查法参考[《三命通会》卷三](https://zh.wikisource.org/wiki/三命通會/卷三)、[常用神煞出处与取法](https://baziseal.com/zh-hans/symbolic-stars)、[隔角](https://xuebz.com/baike/shensha/ge-jiao-sha)和[披头](https://www.cantian.asia/wiki/ja/shensha/pitou/)。年日并查时保留两个来源，学堂和词馆兼取年柱纳音与日干，天罗地网兼取年日支配对与年柱纳音查日支。天官贵人保留原表的庚见丑，另有[庚见亥](https://www.mingcharts.com/article/tianguan-guiren-chafa)等异说。覆盖全部已接入的神煞只表明当前取法可复现，尚无统一底本能证明所有版本都应相同。
- 跑全库测试用 `uv run python -m unittest`。示例用 `uv run python examples/bazi_chart_api.py`。旧格式的示例和 JSON Schema 仍由 `examples/bazi_example.py` 提供。
