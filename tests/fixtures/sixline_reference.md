# 六爻基准来源与测试范围

`sixline_reference.json` 是独立整理的固定表，没有从 divicast 输出生成预期值。
`bits` 是初爻到上爻，`1` 为阳、`0` 为阴；静盘测试分别以标准值 7、8 输入。

- 64 卦名、阴阳、卦宫、世应及八纯卦的纳甲六亲：核对
  [《增删卜易》八卦各宫全图](https://zh.wikisource.org/wiki/增刪卜易/3/八卦各宮全圖)
  与[《卜筮正宗》卷一](https://www.shidianguji.com/book/AMNL0060/chapter/1ma05akk4w74j)
  的六十四卦名、纳甲装卦歌、安世应诀。转录中的“来土”“辰士”等明显字误按干支表
  与另一来源校正为未土、辰土，不直接复制 OCR。
- 伏神：姤的二爻寅木妻财，遁的初爻子水子孙、二爻寅木妻财，按乾宫首卦及
  《增删卜易》飞伏神章核对。
- 混合动爻：旧编码 `[0,1,2,3,0,1]` 的未济之中孚，人工核对内外卦、动位、
  本宫离火的变爻六亲及亥水伏神；用于保护旧输入与新标准值的等价关系。
- 六神、旬空：卷一起六兽诀及六旬空亡固定表。60 天测试验证相对日柱的正确性与
  覆盖，不宣称由此独立验证整个公历转干支算法。
- 2026 立春：香港天文台年历记为 2 月 4 日 04:02（UTC+08:00，分钟精度）。
  [年历](https://www.hko.gov.hk/tc/gts/astron2026/files/HKO_almanac_2026.pdf)
  测试 04:00、04:30 的月年柱切换。DE421 的立春时刻约为 04:02:07.951，
  秒级测试分别在 04:02:07 和 04:02:08 核对。
- 子时：2026-09-16 22:59:59／23:00 与翌日 00:00，固定当前晚子时换日口径，
  同时检查日柱、旬空和六神。具体干支属于已核对的回归样例，日界依据为
  [Tyme 默认 EightChar provider](https://6tail.cn/tyme.html)。

`test_sixline_crosscheck.py` 对 4,096 种标准爻值组合逐爻核对本变卦。
`test_sixline_contract.py` 枚举 8 种三硬币状态验证随机起卦的 1:3:3:1 权重和可复现性。
CLI 项目另保留参数、退出码、JSON 通道与协议等价的集成测试。

这些基准检查排盘与输入协议，不是预测命中率测试。

## 古籍原例与独立日期锚点

`sixline_witnesses.json` 另存 17 份带出处的卦图或定例。与 64 卦固定表不同，
这里用的是书中具体盘例；预期值不取自本库输出。每份数据有版本或篇章定位：

- 《增删卜易》：八宫图、六神、六冲、飞伏等章。关键反例是泽天夬变天风姤，
  两个动爻化出的丑、戌都是**兄弟**，不是以姤自身乾宫推得的父母。
- 《卜筮正宗》：乾宫八卦定例、十八问答的第一问和第九问。电子转录与影印或规则
  表冲突时不直接抄作基准。例如[国图影印第 39 页](https://upload.wikimedia.org/wikipedia/commons/b/b7/NLC892-GBZX0301013045-259368_%E5%8D%9C%E7%AD%AE%E6%AD%A3%E5%AE%97_%E5%8D%81%E5%9B%9B%E5%8D%B7_%E7%AC%AC1%E5%86%8A.pdf#page=39)
  的雷火丰外卦纳庚，不从电子转录的戊。同一古例被多本书收录不算多个独立盘。
- [《京氏易传》四库本卷上](https://zh.wikisource.org/wiki/京氏易傳_(四庫全書本)/卷上)
  可复核坎宫次序及游魂、归魂世应；[《卜筮全书》起六神诀](https://www.shidianguji.com/zh/book/HY1394/chapter/1l3wdoooukqb8)
  可交叉核对六神。两书的飞伏概念或取法不可用作本库缺亲从本宫首卦借伏的预期。
- 香港天文台：另测惊蛰前后换月、春分前后不换月；两个现代等价时刻从年历可核对
  日干支和相邻节气，再按节月、时干规则推出四柱。古例给出的月支、日干支用显式
  四柱重放，不臆配古代公历日期；未见记载的年、月干、时与显示时间不作历史断言。

`lines` 按初爻到上爻，依次为「可选天干 + 地支 + 六亲简字」（父/兄/子/财/官）。
`changed`、`hidden` 以一基爻位标识；未标伏神不等于断言无伏神。古籍只画实际
动爻时，不将静爻在完整变卦中的干支解释为化出。旬空如未完整写出，可按书中日柱
和六旬表补齐；「螣蛇／腾蛇」统一采用当前接口字形。

全组合测试先用八纯卦固定纳甲表拼合内外卦，按本宫五行计算六亲，与外部的 64 卦表逐爻对照。
4,096 个组合各排一次，按核过的表检查本变卦名、阴阳动静、干支五行、六亲、世应、伏神及两侧的六合/六冲标签。
不把这 4,096 盘算作独立文献实例。覆盖不等于验证所有神煞流派、所有历史日期、
节气秒值、真太阳时或断卦预测。

## 全量外部交叉回归

`sixline_crosscheck.json` 固定了两类新增基准：

1. **64 本卦 × 6 爻**：从《增删卜易·八卦各宫全图》固定修订 2100341 逐格
   转录，保留原卦题、原字、阴阳和世应。仅转换孙／财／应这三个字形后，375 条
   可直接对应；9 条另列原文和校改，不把校改后的数据伪称成原图。
   乾三、解二、随三、泰三的「士」和升四的「则」属字形差异；兑上作「来」，
   按《卜筮正宗》卷一兑宫表作未；同表困初为寅财，且坎内初纳寅，并非卯。
   明夷四「五上」按坤外初纳癸丑和《增删卜易》师之明夷盘作丑土；
   夬四缺阳爻画，同书夬之姤的本卦栏可补。
   卦题「山雷顧」按上下卦和《卜筮正宗》卷一六十四卦名识别为颐。
   古图不逐爻列天干；天干另用纳甲歌和外部程序复核。
2. **64 × 64 = 4,096 本变组合**：实际运行两个固定提交的 JavaScript 排盘
   程序，输入 6–9（初至上爻），不调用它们的公历转换作为基准。
   `liuyao-graph` 直接调用 `buildChart`，甲子日、寅月；跳过页面初始化
   和展示。对 Divicast 的本变卦、卦宫、阴阳与动位、本卦世应、纳甲干支与五行、
   两侧六亲、本卦伏神及两侧六合/六冲/游魂/归魂均无差异。
   原始 4,096 个输出检验过能无损压缩为 64 个静卦记录与宫五行六亲对应表
   （限上述比较字段，动位由本变阴阳是否不同确定）。JSON 存这个压缩后的
   基准。另直接用外部程序的 `getXunkong` / `getGod6` 核对 60 干支日的
   旬空、六神；不是 60 个公历日期转换测试。

第二程序 `SachengDivination` 直接调用 `analyzeHexagram`。以第一程序的结果
作对照：4,096 盘的本宫、世应及本变纳甲干支/五行一致。卦名、六亲、伏神存在
差异，按字段保存计数和原始示例，**不**作为该字段的回归真值。例如其查表会把
山地剥输出为地山谦，纯坤上爻酉金也输出兄弟而非子孙；变爻还使用变卦自身
宫五行，与《增删卜易》夬之姤明确以本宫定化爻六亲的口径不同。
外部软件不是古籍，也不能用多数票覆盖有出处的规则。

离线重放：`uv run --locked --group test python -m unittest tests.test_sixline_crosscheck`。
全量是卦象与所列字段的覆盖，不等于所有公历时刻、节气精度、神煞规则或其他流派
都已穷举。保留前一轮有出处的 17 份原例和历法锚点。

## 十三项六爻神煞

`sixline_witnesses.json` 的三张表分别按日干、日支三合局和月支查值，供领域对象、标准输出和时间边界测试共用。
固定寅月遍历六十甲子日，再固定甲子日变更月支，可以分别检出取错日干、日支或月支的问题。

- 天乙贵人依《卜筮正宗》贵人歌，庚辛取午寅。文昌、禄神和本库阳刃按十干逐项核对。
  本库阳刃取帝旺，从禄位起阳干顺一、阴干逆一。《卜筮正宗》另载阴干顺行的羊刃，乙日取辰，本库取寅。[贵人歌](https://changxianyi.com/guji/bushi/wz-20260915/chapter-026/) · [禄马羊刃歌](https://changxianyi.com/guji/bushi/wz-20260915/chapter-025/) · [十干对照表](https://github.com/murInJ/liuyao-graph/blob/6ebc6e67168352c786ecfe924c12c0305c78a10a/app.js#L72-L75)
- 驿马、桃花、劫煞、华盖、将星和灾煞按四个三合局复核。华盖取墓库，申子辰取辰、巳酉丑取丑、寅午戌取戌、亥卯未取未。[《三命通会》卷二](https://zh.wikisource.org/zh-hans/三命通會_(四庫全書本)/卷02) · [《新命理探原》第 132 页](https://upload.wikimedia.org/wikipedia/commons/4/4a/NCL-000002203_%E6%96%B0%E5%91%BD%E7%90%86%E6%8E%A2%E5%8E%9F.pdf#page=132) · [三合局对照表](https://github.com/murInJ/liuyao-graph/blob/6ebc6e67168352c786ecfe924c12c0305c78a10a/app.js#L67-L83)
- 谋星按日支三合局取与华盖相冲的一支。天喜按春夏秋冬分别取戌、丑、辰、未，天医取月建前一支。三项均按固定版本的六爻表核对。[天喜月支表](https://github.com/rushwei/xuan/blob/b581a5bc85172ca75a506d690be2d2fe534e76f8/src/main/java/com/xuan/core/liuyao/LiuYaoMaps.java#L1230-L1253) · [谋星和天医表](https://github.com/rushwei/xuan/blob/b581a5bc85172ca75a506d690be2d2fe534e76f8/src/main/java/com/xuan/core/liuyao/LiuYaoMaps.java#L1436-L1484)

## 只给时间：梅花年月日时法

`DivinatorySymbol.from_meihua_time(now)` 是显式入口；原来只传
`DivinatorySymbol.create(now=...)` 仍模拟三枚硬币，不是时间映射。
新入口仅按梅花法取得六个爻值，之后照既有六爻规则装盘。

- **算法原文**：[《梅花易数》卷一](https://zh.wikisource.org/wiki/梅花易數/卷一)
  的《周易卦数》《卦以八除》《爻以六除》《年月日時起例》。农历年支序 +
  月 + 日定上卦，再加时支序定下卦和一个动爻；除尽分别取八和六。
  《观梅占》（革初爻变咸）和《牡丹占》（姤五爻变鼎）都用现代同农历条件重放；
  这些公历时间不是原事发生日期。
- **日期来源**：香港天文台
  [2025 年 CSV](https://data.weather.gov.hk/weatherAPI/hko_data/calendar/nongli_calendar_2025.csv)、
  [2026 年 CSV](https://data.weather.gov.hk/weatherAPI/hko_data/calendar/nongli_calendar_2026.csv)。
  用其公农历对照表计算预期值，不用 Divicast 或 Tyme 生成期望。
  本次核对了这两年 730 天的农历年支、月日、闰月标志。
  取正月初一换农历年，不能用按立春取值的 Tyme `LunarDay.get_year_sixty_cycle()`；
  例如 2025 年正月初一是巳年，而 2026 年立春当天起卦仍取巳年。
- 两条跨年样例取自 2020 年公历与农历对照表。1 月 24 日 23:59:59 是亥年腊月三十子时，
  得蹇初爻变既济。1 月 25 日 00:00:00 是子年正月初一子时，得噬嗑四爻变颐。
  生成器使用表中两日的农历日期独立计算爻值。[香港天文台 2020 年对照表](https://www.hko.gov.hk/en/gts/time/calendar/pdf/files/2020e.pdf)
- 晚子时的日柱以 2026 年 12 月 16 日甲子日回推。2025 年 1 月 28 日、29 日分别早
  687 天和 686 天，对应丁酉、戊戌。1 月 28 日 23:00 按午夜日界取丁酉，
  按 23 点日界取戊戌，两个口径均取壬子时柱。[香港天文台 2026 年十二月历](https://my.weather.gov.hk/en/gts/astron2026/files/2026cal12.pdf#page=1)
- **项目口径**：输入调用方转换好的 UTC+08:00 民用时间（无时区 datetime）。
  农历日期在 00:00 换，23:00 先进入子时；闰月同本月编号。这是本入口的
  明示口径，不宣称原书规定了现代时区、闰月和晚子时细节。六爻装盘的日柱换日
  仍由既有 `calc_rules` 决定，并不反过来改变时间起卦。
- **覆盖证明**：下卦取总数模 8，动爻取同一总数模 6，两者奇偶必须相同
  （余零分别记作 8 和 6，奇偶不变），因此每个本卦最多对应 3 个动爻，
  上限为 64 × 3 = 192。遍历天文台公历日期与 12 时辰后实际找到全部
  192 对。本卦、变卦各覆盖 64 个。为每对选取样本时优先补上较少出现的农历月份，
  这 192 例分布在 162 个公历日期，含辰、巳、午年支、十二个月份及闰六月。
- CSV 另存两条古例、14 个春节、立春及闰月样本，以及十二个时辰交界的前一秒和整点，共 232 行数据。
  十二对交界分别取 2015 至 2026 年的一个农历月初，覆盖十二个年支及十二个月份。
  例如 2021 年 3 月 13 日（二月初一）12:59:59 取午时，13:00:00 取未时。[香港天文台公历与农历对照表](https://www.hko.gov.hk/en/gts/time/conversion.htm) · [2021 年表](https://www.hko.gov.hk/en/gts/time/calendar/text/files/T2021e.txt)

`sixline_meihua_time.csv` 已固定进仓库，单测不联网。重新编制时先下载上述
两份来源 CSV，再运行
`uv run python tests/fixtures/generate_meihua_time.py hko2025.csv hko2026.csv`；
生成器校验来源文件 SHA-256，使用固定上下卦名表与外部卦图，不导入生产代码。

## 真实时间 + 铜钱计数联动回归

`sixline_coin_time.json` 保存 8 组北京时间与六次背面枚数（均由初爻到上爻）。
每组时间都以背面枚数、互补的字面枚数和标准爻值分别调用 `DivinatorySymbol.create`，共 24 次。
三种输入按相同子时口径从时间计算四柱，逐爻预期共用 `sixline_crosscheck.json`。

- **钱面**：[《卜筮正宗》卷一](https://www.shidianguji.com/zh/book/HY0057/chapter/1lqy84czpirdb)与
  [《卜筮全书·以钱代蓍法》](https://www.shidianguji.com/zh/book/HY1394/chapter/1l3wdooougilw)
  按零、一、二、三背对应交、单、拆、重（6、7、8、9），自下向上装卦。
  困之恒、大过之鼎是在香港天文台年历中找出同月支、同日干支的现代时间，
  依据原盘爻象还原等价的铜钱计数，不是声称古籍记录了实际币面或现代时间。
  芒种例借用《增删卜易》夬之姤的卦形；剩下的未济之中孚是外部基准中的
  对照盘，不是历史占例。
- **时间**：[香港天文台 2026 年六月历](https://www.hko.gov.hk/tc/gts/astron2026/files/2026cal06.pdf#page=1)
  给出 6 月 5 日庚戌、6 日辛亥、8 日癸丑、9 日甲寅。芒种为 6 月 5 日
  23:48（UTC+08:00），与[日本国立天文台](https://eco.mtk.nao.ac.jp/koyomi/yoko/2026/rekiyou262.html)
  的 6 月 6 日 00:48（JST）相符。用 23:15 和 23:55 检查换月而不换卦，
  不假定精确到秒。另在 6 月 8 日 23:00 前后检查默认换日导致的日柱、旬空、
  六神和华盖变化，并明确测试同一时刻的午夜换日选项。天文台年历是时间锚点，
  不表示天文台背书子时流派或安卦规则。
- **盘面**：纳甲、五行、六亲、伏神及世应取已外部核对的
  `sixline_crosscheck.json`；两种同刻不同币面得不同卦，同币面跨交节或换日
  保持原卦和动位。这组日期检查华盖，十三项神煞的完整对照见上文。

离线运行：`uv run --locked --group test python -m unittest tests.test_sixline_coin_time`。

### Joint 2026 time + copper-coin regression

`sixline_calendar_2026.csv` records all 24 solar terms, with UTC+08 civil
times converted from the [NAOJ 2026 almanac](https://eco.mtk.nao.ac.jp/koyomi/yoko/2026/rekiyou262.html).
For the 12 month-opening terms, [Taipei Astronomical Museum, p. 1](https://www-ws.gov.taipei/001/Upload/439/relfile/21703/3425086/28f5213a-4834-4958-a452-81477e358e73.pdf#page=1)
is a second minute-level reference. The pre/post month columns are the
selected 12-jie convention; the other 12 terms do not change the month.
The `tyme_1_3_4_utc08` column is a separate, pinned dependency snapshot,
not independently sourced seconds. In particular, printed 10:53 for 大雪
is not a claim that it changes exactly at 10:53:00. The tests compare
the almanac at ±5 minutes and the independently audited DE421 cutovers at −1/0/+1 second.

The daily oracle advances or reverses the [60-pillar cycle](https://www.hko.gov.hk/en/gts/time/stemsandbranches.htm)
from the [HKO civil 甲子 anchor on 2026-12-16](https://my.weather.gov.hk/en/gts/astron2026/files/2026cal12.pdf#page=1).
Year/month/hour expectations apply the documented start of spring, month
and rollover conventions, and the month/hour stem sequences in
[《三命通会·论遁月时》](https://zh.wikisource.org/wiki/三命通會_(四庫全書本)/卷02).
The alternate midnight convention keeps the civil day pillar at 23:00
while sharing the next-day 子 hour pillar. It does not create a second
coin-casting method.

The offline suite uses `DivinatorySymbol.create(now, coin_counts=...)`
(with `now` passed by keyword); calendar and coin expectations are built
independently and are not generated by the production chart. It covers:

- All 4,096 physical cast states in **each** of the six joint boundary
  instants (芒种 −1 second and at the transition, 23:00 −1 second and at
  rollover, 00:00 −1 second and at rollover), both face encodings and both
  day conventions. Detailed static chart fields and serialized input
  provenance are also asserted at the first instant.
- Every clock boundary in civil 2026 (00:00 and each odd hour),
  checking its neighbors in 2026, plus the 12 DE421 jie transitions.
  This covers every civil date, every hour-branch segment and all 60 day
  pillars under both conventions, using a fixed explicit coin record.
- Start/end of each almanac window and all 12 non-switch windows using
  that same fixed coin record.

This is a compact partition, not a dump with every timestamp × cast.
The current implementation derives the hexagram pair, moving lines and
line relationships from the coin cast; calendar derivation does not
choose those values. The literal output also includes the input timestamp,
which is not a finite chart-state identifier. The new tests do not
independently certify every decorative field, other years, time-zone
adapters, or the absolute astronomical accuracy of Tyme's seconds.

### DE421 solar terms

The packaged `solar_terms_de421.csv` contains the 24 terms of each year from 1972 through 2052.
These are the complete years covered by both leap-second UTC and the DE421 kernel.
Each entry is the first whole UTC+08:00 second when the apparent geocentric ecliptic longitude
of date reaches its target. The table uses Skyfield 1.55's built-in leap-second history.
Future UTC times assume no additional leap seconds. After a new leap second is announced,
update the generator's pinned leap-second data and regenerate the table.
Run the command in `generate_solar_terms.py` and redirect stdout to the packaged file to reproduce it offline
once the listed packages are installed. Years outside the table use the pinned Tyme calculation.

The separate
`sixline_jie_de421_audit.csv` is reproducible with
`check_sixline_jie_seconds.py`. It brackets the roots of the Sun's
geocentric apparent ecliptic longitude of date using Skyfield and
the JPL DE421 kernel. All 12 DE421 roots round to the recorded official
minutes. Tyme 1.3.4 cuts over 16.1–18.5 seconds earlier within this set.
The fractional digits record the calculation, not an uncertainty bound.

With the fixed back-face counts (3,1,1,1,1,0) at Beijing 2026-06-05 23:48:10,
the result is 夬→姤 in 癸巳月. The transition to 甲午月 occurs at 23:48:22.

`check_sixline_jie_seconds.py --bazi` reproduces `bazi_terms_de421_audit.csv` for
the 14 transitions used by the external bazi-mcp golden set. The 34 boundary
samples retain their original −1/0/+1-second positions relative to the independently
audited cutovers. Their original timestamps are also checked against the four pillars,
zodiac and fortune direction on the applicable side. The other 38 samples use their original inputs.
At the original timestamps, seven 立春 cases change year and month (2014 at +0 s and
2020, 2023 and 2025 at +0/+1 s). Six 2024 post-jie cases change month (惊蛰, 清明,
立夏, 立秋, 寒露 and 大雪).
