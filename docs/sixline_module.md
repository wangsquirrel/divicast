# 六爻模块当前功能说明

本文档描述 `divicast` 当前六爻排盘模块已经实现的能力、输出范围、测试覆盖和已知边界。
内容以当前代码为准，不再保留旧版“变更记录”式描述。

## 模块定位

六爻模块的目标是提供一套可编程调用的六爻排盘能力，适合作为：

- Python 业务代码中的排盘底层库
- MCP / API 的排盘与结构化输出依赖
- 卦盘展示、检索、对照分析的基础能力层

当前模块更偏向“结构化排盘 + 稳定输出”，其中：

- 起卦时间、四柱、月建、日辰、空亡等属于时间事实层
- 本卦、变卦、六亲、六神、世应、伏神等属于卦盘装配层
- 神煞、卦身、香闺、床帐等属于补充展示信息

当前模块不包含分析层，重点是把六爻盘面本身完整输出出来。

## 代码结构

六爻相关代码位于：

- `src/divicast/sixline/divinatory_symbol.py`
- `src/divicast/sixline/casting.py`（输入归一化、校验与来源记录）
- `src/divicast/sixline/output.py`
- `src/divicast/time_utils.py`（按次调用的历法规则与时间元数据）

相关基础实体位于：

- `src/divicast/entities/trigram.py`
- `src/divicast/entities/ganzhi.py`
- `src/divicast/entities/liushen.py`
- `src/divicast/entities/relative.py`
- `src/divicast/entities/daemon.py`
- `src/divicast/entities/wuxing.py`
- `src/divicast/base/symbol.py`

## 已实现的核心能力

### 1. 起卦入口

以下起卦方法均返回装配完成的 `DivinatorySymbol`。手动录入顺序为初爻到上爻。

| 起卦方法 | 用途 |
| --- | --- |
| `DivinatorySymbol.cast_random()` | 每爻模拟三枚公平硬币，6、7、8、9 的权重为 1∶3∶3∶1 |
| `DivinatorySymbol.from_line_values(line_values)` | 录入六个标准爻值，6 老阴、7 少阳、8 少阴、9 老阳 |
| `DivinatorySymbol.from_coin_counts(coin_counts, coin_side="text")` | 录入六次铜钱计数，每次 0–3 枚。必须用关键字 `coin_side` 声明数的是字面（`"text"`）还是背面（`"back"`） |
| `DivinatorySymbol.from_meihua_time(now)` | 按梅花年月日时法起卦，须传入已换算为 UTC+08:00 的无时区时间 |

传统铜钱法按字面计 2、背面计 3 相加。字面枚数 0/1/2/3 对应标准值 9/8/7/6，
背面枚数则对应 6/7/8/9。使用现代硬币时，先约定哪一面对应传统字面。
手动输入会被保存为不可变记录，传入 `None`、空序列或非法数值会抛出 `ValueError`。

兼容入口 `DivinatorySymbol.create(cnts=None, now=None, bazi=None, *, line_values=None, coin_counts=None, coin_side=None, calc_rules=None)`
已弃用，调用时发出 `DeprecationWarning`。旧入口的三种记录互斥，全部为 `None` 时随机起卦。
已有子类若重写了 `create()`，`from_meihua_time()` 会继续调用该重写方法装盘。
回放历史 `yaogua` 可用 `create(cnts=yaogua)` 保留 `legacy_yaogua` 来源。
若改用 `from_line_values([code + 6 for code in yaogua])`，则按相同爻值排盘，来源记作 `line_values`。

随机起卦和两个手动入口均接受仅限关键字的 `now`、`bazi` 和 `calc_rules`。

- 只接受 `naive datetime`
- 调用方必须先完成时区、地点、真太阳时等归一化
- 库内不做时区换算和真太阳时修正
- 省略 `now` 时，从系统时钟读取当前北京时间（UTC+08:00），按此时间排盘
- 所有年份以 Tyme 给出的北京时间（UTC+08:00）整秒为交节时刻，与八字共用此口径
- 默认按立春换年、十二节交接换月、23 点换日，不读取或修改全局 `LunarHour.provider`
- `calc_rules={"zi_hour": "default_next_day"}` 为默认规则；
  `lunar_sect2_day_same` 为 Tyme 流派 2，晚子时日柱仍属当天、0 点换日，时柱沿用该流派算法
- 未知规则会报错；共享四柱函数同样按次调用选择日界
- 显式 `bazi` 与 `calc_rules` 互斥。此时元数据标为 `pillar_source=provided`，
  不声称四柱由 `now` 推导，也不编造其日界或节气口径

按农历年月日时起卦使用 `DivinatorySymbol.from_meihua_time(now, *, calc_rules=None)`。
传入已换算为 UTC+08:00 的无时区 `datetime`。年支在农历正月初一换年，
农历日期在午夜更替，23:00 进入子时，闰月沿用本月编号。`calc_rules` 决定装盘的四柱日界。
只传 `now` 给 `DivinatorySymbol.create` 会模拟三枚硬币。

### 2. 起卦时间四柱

当前已实现：

- 根据起卦时间生成年柱、月柱、日柱、时柱
- 将四柱封装为共用的领域 `FourPillars`，每柱均为 `SixtyJiazi`
- 将日柱推导为空亡
- 将月柱地支输出为月建
- 将日柱地支输出为日辰

`DivinatorySymbol.bazi` 和显式输入 `bazi=` 使用同一个 `FourPillars` 类型，时柱字段为 `hour`。
构造方式、历法边界及旧容器迁移见[干支与四柱领域对象](domain_values.md)。

六爻模块中的八字主要用于：

- 排六神
- 定空亡
- 取神煞
- 输出卦盘时间背景

### 3. 本卦与变卦生成

当前已实现：

- 根据 6 爻铜钱结果生成六个爻位
- 生成本卦
- 生成变卦
- 识别内卦与外卦
- 识别卦宫
- 识别六合卦、六冲卦、游魂卦、归魂卦等卦型标签

当前既支持：

- 本卦盘面展示
- 变卦盘面展示
- 结构化输出中同时返回本卦与变卦信息

### 4. 六亲、六神、世应、伏神

当前已实现：

- 安六亲
- 安六神
- 安世应
- 缺亲时补伏神
- 区分本卦爻与变卦爻
- 标注动爻

每个爻位当前可包含：

- 六神
- 本卦爻信息
- 变卦爻信息
- 是否动爻
- 是否世爻
- 是否应爻
- 是否带伏神

### 5. 纳甲、装支、五行

当前已实现：

- 按内卦 / 外卦装天干
- 按卦宫规则装地支
- 计算各爻五行
- 基于本卦所属卦宫五行装六亲

当前这些信息已经足够支持：

- 终端盘面展示
- 结构化接口输出
- 上层系统继续断卦或做规则分析

### 6. 六爻神煞与附加信息

当前已经实现：

- 天乙贵人
- 驿马
- 桃花
- 文昌
- 禄神
- 劫煞
- 华盖
- 将星
- 天喜
- 天医
- 阳刃
- 灾煞
- 谋星

天乙贵人、文昌、禄神、阳刃按日干取，天喜、天医按月支取，其余七项按日支三合局取。
本库的阳刃取日干帝旺，从禄位起阳干顺行一支、阴干逆行一支。乙日取寅，丁己日取巳，辛日取申，癸日取亥。
《卜筮正宗·禄马羊刃歌》另有阴干也顺行的取法，其中乙日取辰。[取法与核对来源](../tests/fixtures/sixline_reference.md#十三项六爻神煞)

此外，还实现了：

- 卦身
- 香闺
- 床帐

这些信息当前主要用于：

- 传统六爻盘面展示
- MCP / API 的结构化返回
- 上层系统对照展示

## 已实现的结构化输出

### 1. 标准输出对象

当前六爻模块的统一输出结构为：

```python
StandardDivinatorySymbolOutput
```

顶层包含：

- `yaogua`
- `line_values`（标准 6–9 爻值）
- `casting`（起卦方式、手动输入或按时间推导的六值，以及适用的钱面）
- `calendar`（实际历法规则或显式四柱来源）
- `time`
- `bazi`
- `yuejian`
- `richen`
- `kongwang`
- `guashen`
- `chuangzhang`
- `xianggui`
- `shensha`
- `benguaming`
- `guagong`
- `bengua_type`
- `bianguaming`
- `biangua_type`
- `yao_1` ~ `yao_6`

`yaogua` 使用旧引擎编码。`casting.input_format` 有五个取值。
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

可以把排好的盘保存为 JSON，再读回同一份记录。

```python
from divicast.sixline import StandardDivinatorySymbolOutput, to_standard_format

payload = to_standard_format(chart).model_dump_json(exclude_none=True)
restored = StandardDivinatorySymbolOutput.model_validate_json(payload)
```

`model_validate_json()` 读取并校验记录中的字段，遇到相互矛盾的爻值会抛出 `ValidationError`。
随包的 `schema.json` 声明 JSON Schema Draft 2020-12，第三方可以依此执行相同的爻值检查。
爻值和铜钱计数都只取整数。Python 起卦方法要求传入 `int`。JSON 按数值判断整数，
例如存档里的 `1.0` 会读为整数 `1`，`1.5`、字符串和布尔值会被拒绝。

### 2. 时间与背景信息

当前已输出：

- 原始摇卦记录
- 起卦时间
- 起卦四柱
- 月建
- 日辰
- 空亡
- 卦身
- 香闺
- 床帐
- 神煞列表

### 3. 本卦 / 变卦信息

当前已输出：

- 本卦卦名
- 本卦卦宫
- 本卦特殊类型
- 变卦卦名
- 变卦特殊类型

### 4. 单爻详细信息

每一爻当前已输出：

- 六神
- 本卦爻六亲
- 本卦爻天干
- 本卦爻地支
- 本卦爻五行
- 本卦爻阴阳线型
- 是否世爻
- 是否应爻
- 是否动爻
- 伏神
- 变卦爻六亲
- 变卦爻天干
- 变卦爻地支
- 变卦爻五行
- 变卦爻阴阳线型

## 已实现的命令行展示能力

当前已实现：

- `rich_draw_divination(ds)`
- `plain_draw_divination(ds)`

这两个函数可以输出：

- 起卦时间背景
- 神煞
- 本卦与变卦
- 六爻逐爻信息
- 动爻、世应、伏神标记

渲染器显示输入协议和阴阳动静。只有真实 `coin_counts` 输入才显示声明过的字面／
背面枚数；旧编码与随机结果不被冒充成用户实际摇出的字背记录。

适合：

- 本地调试
- 命令行查看卦盘
- 示例脚本展示

## 当前依赖

六爻模块当前主要依赖：

- `tyme4py`
- `pydantic`
- `rich`

其中 `tyme4py` 主要用于：

- 根据起卦时间生成四柱
- 提供六爻时间背景所需的干支能力

## 当前测试覆盖

当前六爻模块已经有专门测试覆盖以下内容：

- 六冲卦判定
- 本卦 / 变卦装配
- 六神、六亲、世应、动爻
- 伏神
- 神煞
- 卦身、香闺、床帐
- 标准输出结构
- JSON Schema 校验

主要测试文件包括：

- `tests/test_divinatory_symbol.py`
- `tests/test_sixline_contract.py` 检查各种起卦输入、随机权重、边界时刻、输入隔离和按次历法。
- `tests/test_sixline_crosscheck.py` 对照古籍和外部卦表，再逐爻核对全部 4,096 种本变组合。
- `tests/test_sixline_meihua_time.py` 覆盖 192 个可达卦对、两条古例、春节、闰月和两种四柱日界。十二个时辰交界各测前一秒和整点，日期覆盖十二年支及十二个月份。
- `tests/test_sixline_witnesses.py` 重放古籍盘例，并对照固定表检查六十甲子日和十二个月支的十三项神煞。
- `tests/test_sixline_coin_time.py` 用同一组日期分别重放标准爻值、铜钱字面和背面三种输入。
- `tests/test_sixline_json.py` 用五种来源的实盘检查 JSON 往返、旧盘兼容以及模型和 Schema 对错误记录的处理。
- `tests/fixtures/sixline_reference.json` 和 `sixline_reference.md`：独立基准及来源说明

此外也有基础实体与时间约束测试，间接支持六爻模块：

- `tests/test_base.py`
- `tests/test_mix.py`

## 当前适合的使用场景

当前六爻模块已经适合：

- 做标准结构化六爻排盘输出
- 驱动卦盘展示页面或终端展示
- 作为 MCP / API 的六爻排盘底层
- 作为上层断卦逻辑、规则分析、搜索系统的输入层

## 当前边界与非目标

以下能力当前没有在库内解决，调用方需要自行处理或接受当前限制：

- 时区自动换算
- 地点经度换算
- 真太阳时修正
- 六爻断卦结论生成
- 用神择取、旺衰裁断、应期判断等高阶分析
- 多流派自由切换的完整公开接口

因此，当前模块更适合作为：

- “排盘事实层”
- “卦盘结构层”

而不是：

- “最终断卦裁决层”

## 对当前状态的简要结论

截至当前代码版本，`divicast` 的六爻模块已经实现了：

- 完整的六爻起卦与本卦 / 变卦生成
- 六亲、六神、世应、伏神、神煞等核心盘面装配
- 标准结构化输出
- 命令行展示
- 基础测试覆盖

整体上，它已经具备“可用的六爻排盘模块”能力，尤其适合做程序化输出和上层系统集成。
如果后续要继续增强，优先方向通常会是：

- 时间口径追踪
- 六爻分析层抽象
- 用神 / 应期 / 断卦规则模块化
- 更完整的神煞与附加术数标签
