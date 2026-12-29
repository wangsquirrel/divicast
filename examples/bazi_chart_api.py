"""从原局查到大运、月内交运和指定时点，最后核对流月补齐的组合。"""

from datetime import datetime, timedelta

from divicast.birth_chart import (
    BirthChart,
    BirthChartRules,
    Gender,
    MonthCommanderMethod,
    PillarPosition,
)


def main() -> None:
    # 已换算好的排盘时间用无时区 datetime。这里为这张盘开启分日司令。
    chart = BirthChart.from_normalized_time(
        datetime(1990, 8, 15, 14),
        Gender.Male,
        rules=BirthChartRules(month_commander=MonthCommanderMethod.SAN_MING_TONG_HUI),
    )
    natal = chart.natal
    print(chart.birth.lunar_date, "四柱", chart.pillars, "日主", natal.day_master)

    # 以月柱为例，沿着对象查十神、藏干、司令和神煞，也可以单独导出需要的字段。
    print("月柱", natal.month.to_dict(include={"ganzhi", "ten_god", "nayin", "xun_void"}))
    for hidden in natal.month.hidden_stems:
        print("藏干", hidden.role, hidden.stem, hidden.element, hidden.ten_god)
    solar_month = natal.solar_month
    if solar_month.commander:
        print("节月", solar_month.start.name, "至", solar_month.end.name)
        print("司令", solar_month.commander.name, "月支本气", natal.month.main_stem.stem)
    for exposure in natal.exposures:
        if exposure.branch_position == PillarPosition.MONTH:
            print("月支藏干", exposure.hidden.stem, "透于", exposure.stem_position)
    for hit in natal.shensha:
        if hit.target == PillarPosition.MONTH:
            print("月柱神煞", hit.star, hit.basis, "见", hit.matched)

    # 按需查看启发式候选和命中条件。
    geju = chart.heuristic_analysis.geju
    if geju.candidate:
        print("候选格局", geju.candidate.value, *geju.basis)

    # 先查三步大运。每一步只与原局比较，无需挑选代表日期。
    luck = chart.luck
    print("顺行" if luck.forward else "逆行", "交首运", luck.start_at)
    for cycle in luck.major_cycles(3, include_relations=True):
        if cycle.relations:
            print("大运", cycle.number, cycle.pillar, *(event.name for event in cycle.relations.events))

    # 2008 立春年的第五节月跨过交运时刻，不能只选月中一天代表整月。
    period = luck.period(2008, include_month_relations=True)
    print("流年", period.annual.pillar, "小运", period.annual.minor, "十二流月", *(m.pillar for m in period.months))
    for segment in period.segments:
        active = segment.major_cycle.pillar if segment.major_cycle else segment.phase.value
        print(segment.start_at, "至", segment.end_at, active)
    for month in period.months:
        if month.segments and len(month.segments) > 1:
            for part in month.segments:
                active = part.major_cycle.pillar if part.major_cycle else part.phase.value
                print(
                    month.pillar, part.start_at, "至", part.end_at, active, "流月直接参与", len(part.relations.direct)
                )

    # 按真实交运时刻判断大运。本例当天从乙酉运进入丙戌运。
    transfer = luck.major_cycle(2).start_at
    if isinstance(transfer, datetime):
        before = chart.at(transfer - timedelta(seconds=1))
        if before.major_cycle:
            print("交运前一秒", before.major_cycle.pillar)
    flow = chart.at(transfer)
    if flow.major_cycle:
        print("交运当秒", flow.major_cycle.pillar, "流年流月流日流时", flow.pillars)
    year = flow.relations(through=PillarPosition.FLOW_YEAR)
    print("流年直接参与", len(year.direct), "背景", len(year.background))
    for event in year.direct:
        print(event.name, "、".join(f"{p.position.value}({p.value})" for p in event.participants))

    # 同一张盘的 2026 年。日柱壬子与流年丙午天冲地冲，卯月补齐时支未与大运亥的拱合。
    spring = chart.at(datetime(2026, 3, 10, 12))
    for match in spring.relations(PillarPosition.FLOW_YEAR).direct_matches:
        print(match.name, match.to_dict()["participants"])
    monthly = spring.relations()  # 默认算到流月
    if monthly.comparison:
        for change in monthly.comparison.changes:
            print(change.kind.value, change.before.name, "→", change.after.name, *change.after.values)


if __name__ == "__main__":
    main()
