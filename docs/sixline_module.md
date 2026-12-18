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

## 既有标准报告与显示

Python 查询包含的内容比现有 `StandardDivinatorySymbolOutput` 丰富。完整四柱和时间仍是 `to_standard_format()` 的前提。仅有月日的古例请直接使用 Python 查询或 `plain_draw_divination()`、`rich_draw_divination()`，转换为旧报告会明确报错。

既有报告无法准确表达的新输入来源（卦名、报数、公历数字、蓍草）将 `casting` 留空。当地时间上下文无法用旧 `calendar` 表达时该项留空，旧报告只显示民用钟面，未携带时区、真太阳时及新增规则。请保留原始起卦记录、时间依据、随机结果和所选规则。

`yaogua` 使用旧引擎编码。旧报告中的 `casting.input_format` 有五个取值。
`legacy_yaogua`、`line_values` 和 `coin_counts` 在 `casting.values` 保存手动输入的六值。
`random_three_coins` 的 `casting.values` 为空，顶层 `line_values` 可用于复现。
`meihua_time` 的 `casting.values` 必须包含六个 6–9 的整数，初爻在前，恰有一个动爻（6 或 9）。
同一个总数按八取余定下卦，按六取余定动爻，余零分别取八和六。因此下卦卦数与动爻位同奇偶，梅花盘共有 192 种可达爻值组合。
梅花盘的 `casting.coin_side` 为空，使用 `exclude_none=True` 时省略。
使用旧版四项枚举的客户端需要更新 Schema 才能读取梅花盘。

`calendar` 含 `time_basis`、`solar_terms`、`year_boundary`、`month_boundary`、
`day_boundary`、`zi_hour`、`pillar_source`。显式四柱的未知口径为 `None`，
使用 `exclude_none=True` 序列化时省略。回读 `pillar_source="provided"` 的记录时，缺省的历法规则仍为 `None`，已记录的规则保留原值。
用 `exclude_defaults=True` 精简保存时，也会保留外部四柱中明确注明的规则，例如 `day_boundary="23:00"`。
`pillar_source` 记录四柱来源，`time_basis` 单独记录盘面时间来源。
显式传入 `now` 对应 `caller_normalized_naive`，省略 `now` 对应 `system_clock_utc8`。固定旧枚举的客户端需更新 Schema 才能校验后一种盘。
旧 JSON 整体缺少 `calendar` 时读回为空。已有 `calendar` 对象但缺少 `time_basis` 时沿用旧默认值 `caller_normalized_naive`。历史记录无法据此还原生成机器的时区。

模型与随包的 `schema.json` 都要求 `yaogua` 恰好有六项合法编码。
回读 `casting` 时也按记录方式校验。例如铜钱记录必须含六个 0–3 的整数，并注明 `coin_side` 为 `text` 或 `back`。
对每个爻位 `i`，标准爻值是 `yaogua[i] + 6`。若来源是传统铜钱计数，
背面枚数应等于 `yaogua[i]`，字面枚数应等于 `3 - yaogua[i]`。旧存档可以只提供 `yaogua` 这一组爻值。

以下是既有报告的存档读取示例。

```python
from datetime import datetime
from divicast.sixline import DivinatorySymbol, StandardDivinatorySymbolOutput, to_standard_format

chart = DivinatorySymbol.from_line_values([9, 7, 7, 7, 7, 7], now=datetime(2026, 6, 8, 23, 30))

payload = to_standard_format(chart).model_dump_json(exclude_none=True)
restored = StandardDivinatorySymbolOutput.model_validate_json(payload)
```

`model_validate_json()` 读取并校验记录中的字段，遇到相互矛盾的爻值会抛出 `ValidationError`。
随包的 `schema.json` 声明 JSON Schema Draft 2020-12，第三方可以依此执行相同的爻值检查。

完整既有字段见 [JSON Schema](../src/divicast/sixline/schema.json)。JSON 整数按数值校验，允许 `1.0`，拒绝 `1.5`、字符串和布尔值。Python 手动起卦只接受整数。

## 验证范围

- [起卦与月日古例](../tests/test_sixline_methods.py)对照 64 × 64 组本变卦的阴阳，核对由卦名、动位和卦对重建的爻值，另测报数、时间与蓍草权重。
- [盘面和关系](../tests/test_sixline_relations.py)覆盖 64 卦、12,288 条明动、两种土长生取法、六十甲子日与十二月支的神煞取值和实际命中。还核对飞伏、双现和不上卦、反伏吟、三合与指定用神。
- [历法口径](../tests/test_sixline_calendar.py)检验深夜交节、晚子时、闰月、当地时间、夏令时和真太阳时。[历法分区回归](../tests/test_sixline_partition.py)核对 2026 年时辰边界和两种换日法，并交叉重放铜钱输入。
- [独立基准及其来源](../tests/fixtures/sixline_reference.md)说明 64 卦、4,096 组合、古例、梅花法和天文历表的证据边界。[报告测试](../tests/test_sixline_json.py)保护现有标准报告与历史存档。
