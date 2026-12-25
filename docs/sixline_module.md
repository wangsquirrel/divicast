# 六爻排盘

从 `divicast.sixline` 导入 `DivinatorySymbol`。起卦方法取得六个标准爻值，装卦统一采用八宫纳甲。Python 调用者可以直接查询单爻、关系和实际命中位置。排盘只给出明确规则能够确定的结果。选择用神、裁定暗动或日破、判断成局及吉凶应期由调用方处理。

## 快速使用

```python
from divicast.sixline import DivinatorySymbol, MonthDay

chart = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=MonthDay("卯", "丙辰"))
assert chart.moving_positions == (1,)
assert str(chart.line(1).transformed.relative) == "妻财"
assert str(chart.line(2).origin.fushen.relative) == "妻财"
assert chart.line(2).transformed is None
```

遁的二爻下伏寅木妻财，初爻发动又化出卯木妻财。两条事实同时保留。月日仅作演示，未假定具体公历时刻。[完整示例](../examples/sixline_chart_api.py)演示飞伏、动化、指定用神和当地时间。

## 起卦

所有爻位以初爻为 1、上爻为 6。序列按初至上排列。标准爻值 6、7、8、9 依次为老阴、少阳、少阴、老阳，只有 6 和 9 明动。`chart.casting` 保存起卦来源，`chart.line_values` 可用于复现阴阳动静。

| 工厂方法 | 输入及取法 |
|---|---|
| `cast_random()` | 模拟三枚公平硬币，各爻独立，四种爻值权重依次为 1、3、3、1。 |
| `cast_yarrow()` | 模拟蓍草余数等可能的模型。每爻从 49 策开始，首变去 9 的概率为四分之一，否则去 5。后二变各去 4 或 8，概率各半。余策除四得爻值，权重为 1、5、7、3。`casting.removals` 保留每爻三变所去策数。[算法依据](https://en.wikibooks.org/wiki/I_Ching/The_Ancient_Yarrow_Stalk_Method) |
| `from_line_values(values)` | 手动录入六个标准爻值。 |
| `from_coin_counts(counts, coin_side="text")` | 六次计数，每次 0 至 3 枚。传统字面每枚 2，背面每枚 3。数 `text` 时爻值为 9 减枚数，数 `back` 时为 6 加枚数。使用现代硬币需先约定对应哪一面。 |
| `from_hexagram("乾", moving_lines=[1])` | 指定本卦和不重复的明动位置，省略动位为静卦。卦名接受简体短名、全名（如乾为天、天风姤）或 `Hexagram`。 |
| `from_hexagrams("夬", "姤")` | 逐位比较本卦、之卦阴阳还原六个爻值。两卦相同为静卦。 |
| `from_numbers(3, 5)` | 两个正整数分别定上、下卦，取两数之和定动位。`add_hour=True` 在和上加装盘时支序，须有时柱。`moving_number=7` 则用独立第三个正整数定动位。两种选项互斥。[取数参考](https://cialloshushu.com/shu/zhan/meihua.html) |
| `from_meihua_time(now)` | 按固定东八区对应的农历年支序、月、日之和定上卦，再加时支序定下卦和动位。子一至亥十二，正月初一换年，闰月沿用本月编号，午夜换农历日期，23 点进入子时。取数见 `chart.meihua`。[年月日時起例](https://zh.wikisource.org/wiki/梅花易數/卷一) |
| `from_gregorian_time(now)` | [现代公历数字法](https://www.yigua.net/mhys)。民用时间的完整年份加月、日、小时（0 至 23）定上卦，再加分钟定下卦和动位。秒数仍用于装盘判交节。 |

报数及两种时间法按先天数乾兑离震巽坎艮坤取卦，除八余零取坤，动数除六余零取上爻。起卦所用钟面与四柱规则分开。当地时间输入时，公历取数用当地民用时间，农历梅花法始终取同一瞬间的东八区农历，真太阳时只影响装盘日时柱及明确使用该时柱的报数加时法。

旧入口 `DivinatorySymbol.create(cnts=...)` 仍可重放 0 至 3 的旧编码，调用时发出弃用提醒。旧码加 6 得标准值，不能据此推断原来数的是哪一面。只传 `now` 给旧入口仍模拟三枚硬币。

### Python 调用迁移

- 使用具名工厂创建 `DivinatorySymbol`，通过 `TimeContext.from_local_time()` 创建当地时间上下文。两者都不接受直接传入派生字段，也不支持 `dataclasses.replace()`。调整规则可用 `replace(chart.rules, earth_growth="fire")`，再用原始输入和新规则起盘。复用随机结果时应传入已保存的六个爻值，避免重新抽取。
- `sixline.divinatory_symbol` 只导出 `DivinatorySymbol`。原来直接调用 `create_line_position()`、`create_first_liushen()` 或 `create_relative()` 的代码，改为传入六个标准值建盘，分别读取 `chart.line(i).origin.line`、`chart.line(1).liushen` 或 `chart.line(i).origin.relative`。
- 工厂直接装配完整实例，不调用子类的 `__init__`。子类的额外处理可放在调用 `super()` 的工厂方法中。旧子类覆盖 `create()` 时仍保留梅花时间工厂对该方法的调用。

## 时间、四柱及月日古例

- `now=datetime(...)` 接收调用者已换算好的无时区钟面。需要外部时区时，先用 `TimeContext.from_local_time(local_dt, timezone="Asia/Shanghai")` 得到时间上下文，再传给 `now`。有偏移的时间按瞬间转换，夏令时重复的无偏移时间须指定 `fold=0` 或 `fold=1`，不存在的时间会报错。
- `TimeContext` 按东八区对应瞬间判定年、月柱，日、时柱默认用当地民用时间。若要用真太阳时，安装 `divicast[solar-time]`，并在构造上下文时传入 `day_hour_basis="apparent_solar"` 与 `longitude`（东正西负）。`chart.cast_at` 记录民用时间，`chart.time_context` 可查 UTC 瞬间、历法时刻和实际日时柱钟面。
- 随机、手动、卦名与报数入口省略时间和月日记录时，读取当前北京时间。两种时间起卦入口都须显式提供时间。
- `bazi=FourPillars(...)` 直接采用调用者给出的四柱。可附无时区显示时间，缺省显示当前北京时间，时间与四柱来源独立。不能同时指定当地时间上下文或旧参数 `calc_rules`。
- `month_day=MonthDay("卯", "丙辰")` 仅依据月支、日柱装盘，与 `now`、`bazi` 和 `calc_rules` 互斥。此时 `cast_at`、`bazi`、`solar_month` 均为 `None`，不补造年、月干、时柱或日期。外部四柱与古例都可以选择神煞与土长生取法，日界配置不改变已给定的日柱。

`chart.day`、`month_branch`、`day_branch`、`xun_start`、`kongwang` 分别为日柱、月建、日辰、旬首、旬空。按时间推算四柱时，`chart.solar_month` 给出本月起节 `start`、下月起节 `end` 和当前节气 `current_term`，当秒入新月。当地时间盘将节气标为带 +08:00 偏移的实际瞬间。仅给四柱时无法据此推定节月起止，返回 `None`。历法的秒级与历史边界见[已知问题](known_issues.md)。

## 每盘规则

使用 `rules=SixLineRules(...)`，提供枚举或对应配置字符串。读取 `chart.rules` 得到不可变规则。默认值列在每行第一项。

| 参数 | 枚举及配置值 | 适用范围 |
|---|---|---|
| `day_rollover` | `DayRollover.ZI_HOUR`（`23:00`）、`MIDNIGHT`（`00:00`） | 午夜换日时 23 点日柱仍属当天，时柱沿用 Tyme 晚子时算法。 |
| `tianyi` | `TianyiMethod.GENG_YIN_WU`（`geng_yin_wu`）、`GENG_CHOU_WEI`（`geng_chou_wei`） | 按日干取天乙贵人，仅庚日分别取寅午、丑未。 |
| `yangren` | `YangrenMethod.DIWANG`（`diwang`）、`AFTER_LU`（`after_lu`） | 由禄位取刃。帝旺法阳顺阴逆，另一法从禄位一律顺推一支。 |
| `earth_growth` | `EarthGrowthMethod.WATER`（`water`）、`FIRE`（`fire`） | 土长生在申或寅，分别与水或火同宫。木、火、金、水的起点依次为亥、寅、巳、申，均顺行。 |

旧 `calc_rules` 仅接受 `zi_hour`。值为 `default_next_day` 或 `lunar_sect2_day_same`，分别对应 23 点与零点换日，与 `rules` 互斥。按次选择历法，不读写 Tyme 全局 provider。取法参照[六爻基准](../tests/fixtures/sixline_reference.md)、[天乙取法](https://www.shidianguji.com/book/SK1610/chapter/1kf5v6v49r605)及[《增删卜易》生旺墓绝章](https://zh.wikisource.org/wiki/增刪卜易)。

## 直接查询盘面

- `origin`、`variant` 含各自的卦、全名、内外卦、卦宫、宫五行、世序和特殊卦型。`relative_palace` 为本盘装六亲的依据，两侧均用本卦宫。例见[夬之姤](https://zh.wikisource.org/wiki/增刪卜易/3)。
- `subject`、`object`、`intervening_lines` 是世爻、应爻及间爻。`moving_positions`、`moving_count`、`only_moving`、`only_static`、`is_static`、`is_all_moving` 分别表示动位、动数、独发爻、独静爻、静卦、六爻全动。未满足独发或独静时对应爻为空。
- `chart.line(1)` 等同于 `chart.lines[0]`。每个爻位保存标准值、老少阴阳、六神、本爻 `origin`、完整之卦同位 `variant`。只有明动才有 `transformed` 和 `change`。静爻的同位干支即使改变，也不能当作实变。
- 本爻、实际化爻、伏神都可查干支、五行、六亲、阴阳、旬空 `is_void`、月破 `is_month_break`、日冲 `is_day_clash`。爻的阴阳取卦画，不能用所纳地支的阴阳代替。
- `missing_relatives` 按本卦求缺亲，`transformed_missing_relatives` 是其中又随明动化出的六亲。伏神见 `line.origin.fushen`，`source_hexagram` 指向本宫首卦。伏神和之卦同位均不带世应身份。[飞伏定例](https://www.shidianguji.com/zh/book/HY1439/chapter/1m70sj37zlik4)
- `guashen` 为月卦身，世阳自子、世阴自午，从初爻数至世爻。`chuangzhang` 和 `xianggui` 为其所生、所克五行对应的地支。三个同名的 `*_positions` 属性只列本卦命中位置，无则空，多现则全列。`shi_body_position` 另按持世地支排世身，子午居初、丑未居二，依次至巳亥居上。[世身与月卦身](https://www.shidianguji.com/book/CADAL02094333/chapter/1lb2x1sj262hb) · [床帐与香闺](https://ctext.org/wiki.pl?chapter=629103&if=gb)
- `shensha` 的每项保留神煞名、查法依据、参照干支、目标支及命中爻位。天乙贵人、文昌、禄神、阳刃按日干，天喜、天医按月支，驿马、桃花、劫煞、华盖、将星、灾煞、谋星按日支。天喜取春戌夏丑秋辰冬未，天医取月建前一支。`matching_lines(*branches)` 按地支查本爻、实际化爻及伏神，命中位置区分来源。

用 `chart.resolve_line(hit)` 可以从地支查询、神煞、用神关系或组合的参与者中找回具体爻。只接受本盘的本爻、实际化爻和伏神命中。月建、日辰、静爻的之卦同位和其他卦盘的命中都不能用作本盘爻。以下示例中，直接取 `chart.line(1).origin` 会得到辰土，按命中来源则能取到卯木。

```python
from divicast.entities.ganzhi import Dizhi
from divicast.sixline import DivinatorySymbol, MonthDay

chart = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=MonthDay("卯", "丙辰"))
changed, hidden = chart.matching_lines(Dizhi.Mou, Dizhi.Yin)
assert chart.resolve_line(changed) is chart.line(1).transformed
assert chart.resolve_line(hidden) is chart.line(2).origin.fushen
assert str(chart.for_yongshen(changed).yongshen.element) == "木"
```

## 确定性关系

`BranchRelation` 的五行方向统一从 `source` 指向 `target`。例如 `line.origin.day.element` 为“生”表示日辰生本爻，`line.change.back.element` 为“克”表示实际化爻回头克本爻。长生阶段 `stage` 取目标五行在来源地支的位置。临值、六合、冲、害、地支六破和刑分别保留，月建相冲所说的月破和地支六破是两个概念。

| 查询 | 方向与范围 |
|---|---|
| `line.origin.month`、`line.origin.day` | 月建、日辰分别对本爻。实际化爻和伏神可作同样查询。日冲不直接判暗动或日破。 |
| `line.flying_to_hidden` | 飞神对本位伏神。没有伏神则为空。 |
| `chart.changes` | 仅明动。每项可查本位动爻、实际化爻、回头生克、化冲合、进退和化出地支所临长生阶段，化空与化月破直接读化爻。 |
| `chart.relations.pairs` | 本卦 15 对位置，按从下至上两两列举。五行方向从低位到高位。 |
| `chart.relations.groups` | 仅表示地支组合，保留参与来源、各个位置和半合或拱合所缺的支。 |
| `chart.for_yongshen(use)` | 显式传入五行、具体爻或本盘爻的命中位置。传入整个爻位时取本爻。分别列出用、原、忌、仇对应的五行与命中位置。生用者为原，克用者为忌，克原且生忌者为仇。 |

**进退与反伏吟。** 进退只比较本位明动前后的地支，依据[《卜筮正宗》进退神论](https://www.shidianguji.com/zh/book/HY1439/chapter/1m70sj7gg8s27)。在本纳甲表下可达寅卯、申酉、丑辰、未戌四对，正向为进、反向为退。爻的 `fanyin`、`fuyin` 看本位明动化冲、化同支。

参照[反吟卦及伏吟卦定例](https://www.zhaosir.online/Books/BookChapterDetail.aspx?did=5)，`relations.lower`、`relations.upper` 分别检查内、外卦。乾巽、艮坤、坎离、震兑互变为方位反吟，乾震互变为伏吟。未变的半卦不计伏吟。两侧同时满足时才标记整卦。整卦反吟中，内外卦沿同一方位轴互变有 16 对。另有 48 对由本库按内外卦分别相对的条件推得，例如屯之睽，内卦震变兑、外卦坎变离。

**地支组合。** 子卯相刑和辰午酉亥自刑按成对关系记录，寅巳申与丑未戌三支齐备记录三刑。缺中神为拱合，缺其他一支为半合。若完整三合已包含同一对参与者，省略该对半合、拱合。其他爻位的同名地支仍分别计算。组合只说明哪些地支同时出现，不能据此断合化或实际作用。

- 本卦六爻与月日一起查，保留至少含一个爻位的组合。
- 每个明动爻的本支与同位化支分别配月建、日辰，检查完整三合及三刑。月日同支时保留两条来源。困之兑、谦之泰的依据见[古籍盘例](../tests/fixtures/sixline_reference.md#古籍原例与独立日期锚点)。
- 每个伏神和实际化爻分别与月日查。完整之卦的静爻同位不参与。
- 内卦初三或外卦四上同时发动时，另查相应两处本支、化支四者中三支齐备的三合组合，逐条保留出处。参考[《增删卜易》三合章](https://zh.wikisource.org/wiki/增刪卜易)。

## 六爻报告 1.0

`chart.report()` 返回不可变的 `SixLineReport`。报告复用本盘的卦爻、规则和关系，导出时不会再次摇卦。按需取单爻、动化或关系时，也可直接调用相应对象的 `.to_dict()` 或 `.to_json()`。

```python
import json
from divicast.sixline import DivinatorySymbol, MonthDay, SixLineReport

chart = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=MonthDay("卯", "丙辰"))
report = chart.report()
data = report.to_dict()
assert data["calendar"]["year"] is None
assert data["lines"][1]["origin"]["fushen"]["ganzhi"] == "甲寅"
assert "yongshen" not in data

# JSON 可直接保存，以后用普通 JSON 工具查看。
saved = report.to_json(indent=2)
assert json.loads(saved) == data
schema = SixLineReport.json_schema()
```

### 报告内容

| 字段 | 含义 |
|---|---|
| `schema_version`、`library_version` | 报告版本为 `"1.0"`，库版本来自安装包元数据，两者分别演进。 |
| `casting`、`line_values` | `casting.input_format` 区分起卦方式，保留对应的计数与币面、卦名与动位、报数、时间取数或蓍草三变记录。所有方法都在 `line_values` 给出从初至上的六个标准爻值，包括随机三钱。 |
| `meihua` | 仅农历梅花时间法输出。给出年支、农历月日、是否闰月、时支及取数过程。 |
| `rules`、`calendar` | 逐盘配置和实际历法依据。含起卦时间及来源、已知干支、月建、日辰、旬首、旬空及可确定的节月信息。 |
| `origin`、`variant` | 本卦与之卦，含全名、上下卦、宫、五行、世序、卦型和装六亲所用的宫。 |
| `subject_position`、`object_position`、`intervening_positions`、`moving_positions` | 世、应、间爻和明动位置。爻位从 1 起算。静卦的动位和 `changes` 都是空数组。 |
| `lines` | 从初至上六项。每项含爻值、老少阴阳、六神、明动标志、本爻、完整之卦同位及飞伏关系。伏神见 `origin.fushen`。 |
| `changes` | 每个明动爻一项。保留位置、两端的 `origin_point` 和 `transformed_point`、回头生克、进退、反伏吟及长生阶段。两端的完整爻见同一位置的 `lines`。 |
| `missing_relatives`、`transformed_missing_relatives` | 本卦缺少的六亲，以及其中由明动化出的六亲。 |
| `body`、`shensha`、`relations` | 卦身、世身、床帐与香闺，神煞依据与命中，爻间关系、地支组合及内外卦和整卦的反伏吟。 |
| `yongshen` | 仅显式指定用神时输出。按具体爻选择时，`selected` 保留来源、爻位和地支。按五行选择时 `selected` 为 `null`。`relations` 与 `chart.for_yongshen(...)` 一致。 |

`calendar.pillar_source` 区分三种情况。

- `time` 表示按时间计算。归一化钟面和系统北京时间分别用 `time_basis="caller_normalized_naive"` 和 `"system_clock_utc8"`。当地时间使用 `"local"`，`time_context` 保留时区、UTC 瞬间与实际排日时柱的钟面。夏令时回拨时，两次相同钟面可以通过 `instant_utc` 区分。
- `provided` 表示外部四柱。`cast_at` 仅记录显示时间。四柱的换日法、交节依据和节月起止均为 `null`。
- `month_day` 表示月日古例。保留 `month_branch`、`day` 和由此可求的字段。未知的年柱、月柱、时柱、时间和历法依据均为 `null`。后两种来源都不会用 `rules.day_rollover` 改写已知日柱。

`calendar.solar_month` 中的 `start.at`、`end.at` 和 `current_term.at` 都使用 `CalendarTime`。通常是 Python 的 `datetime`，导出为 ISO 8601 字符串。遇到 Python 无法表示的儒略历世纪闰日，六爻与八字共用 `JulianLeapTime` 保留原日期和钟面。这两种类型可从 `divicast.sixline` 导入。公元 1000 年惊蛰在归一化时间盘中导出为 `{"year": 1000, "month": 2, "day": 29, "calendar": "julian", "clock": "02:54:17"}`。当地时间盘的节气钟面带 `+08:00` 偏移。

### 选择字段和用神

```python
# 接上例。调用者选择初爻化出的卯木。
report = chart.report(yongshen=chart.changes[0].transformed)
assert report.to_dict()["yongshen"]["selected"] == {"source": "化爻", "position": 1, "branch": "卯"}

# 从动化记录分别取本爻、化爻和回头关系。
change = chart.changes[0]
original = change.origin.to_dict(include={"ganzhi", "relative"})
transformed = change.transformed.to_dict(include={"ganzhi", "relative"})
assert transformed == {"ganzhi": "己卯", "relative": "妻财"}
movement = change.to_dict(include={"back": {"element"}, "progression": True})

# 从整盘选取每一爻的本爻干支和六亲。
fields = {"lines": {"__all__": {"position": True, "origin": {"ganzhi", "relative"}}}}
rows = report.to_dict(include=fields)["lines"]
assert rows[1]["origin"]["ganzhi"] == "丙午"
without_stars = report.to_json(exclude={"shensha"})
```

`include` 和 `exclude` 按导出字段名选择，数组下标从 0 开始。完整爻在 `lines` 展开，静爻的 `variant.source` 为“之卦静爻同位”，明动时为“化爻”。动化关系集中在 `changes`。单独导出 `change.to_dict()` 时，两端仍为 `origin_point` 和 `transformed_point` 引用。要取完整爻或动化详情，先通过 Python 属性 `change.origin`、`change.transformed` 或 `line.change` 取得对象，再在该对象上调用导出方法。静爻的 `line.change` 为 `None`。

[随包 Schema](../src/divicast/sixline/schema.json) 由 Pydantic 根据 `SixLineReport` 的序列化模型生成，等价于 `SixLineReport.model_json_schema(mode="serialization")`。完整报告可按此校验，裁剪或重组后的结构由调用方定义。新报告只负责导出。重新计算时用起卦工厂，查看存档时直接读取已保存的 JSON。

Schema 校验字段类型、各起卦方式的必填项和互斥条件，以及每处引用允许的来源。例如报数的独立动数和加时支互斥，神煞命中和指定用神只允许引用本爻、化爻或伏神。起卦工厂负责将铜钱计数逐位换算为标准爻值，回归测试核对换算和排盘结果。仅校验 Schema 无法发现存档中所有跨字段的计算矛盾。

### 旧版接口

`to_standard_format(chart)` 与 `StandardDivinatorySymbolOutput` 仍对应[旧版 Schema](../src/divicast/sixline/legacy_schema.json)，需要完整四柱和显示时间。旧版对部分起卦方法、当地时间和逐盘规则的记录不完整。校验历史存档时请使用 `legacy_schema.json`。

迁移到 `chart.report()` 后，用 `line_values` 读取标准爻值，用 `lines[0]` 至 `lines[5]` 替代 `yao_1` 至 `yao_6`。整盘不再输出 `yaogua`。文本显示仍可用 `plain_draw_divination()` 或 `rich_draw_divination()`。

## 验证范围

- [起卦与月日古例](../tests/test_sixline_methods.py)对照 64 × 64 组本变卦的阴阳，核对由卦名、动位和卦对重建的爻值，另测报数、时间与蓍草权重。
- [盘面和关系](../tests/test_sixline_relations.py)覆盖 64 卦、12,288 条明动、两种土长生取法、六十甲子日与十二月支的神煞取值和实际命中。还核对飞伏、双现和不上卦、反伏吟、三合与指定用神。
- [历法口径](../tests/test_sixline_calendar.py)检验深夜交节、晚子时、闰月、当地时间、夏令时和真太阳时。[历法分区回归](../tests/test_sixline_partition.py)核对 2026 年时辰边界和两种换日法，并交叉重放铜钱输入。
- [独立基准及其来源](../tests/fixtures/sixline_reference.md)说明 64 卦、4,096 组合、古例、梅花法和天文历表的证据边界。
- [报告测试](../tests/test_sixline_report.py)核对公开导出接口、所有起卦来源、月日古例、4,096 组本变卦、裁剪和随包 Schema。[旧报告测试](../tests/test_sixline_json.py)保护历史存档。修改模型后，在仓库根目录运行 `uv run python scripts/generate_schemas.py` 重新生成随包 Schema。
