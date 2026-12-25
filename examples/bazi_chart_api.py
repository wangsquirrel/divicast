"""从八字原局查到 2008 年，比较同一流年交运前一秒和交运当秒的大运。"""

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
    month = natal.solar_month
    if month.commander:
        print("节月", month.start.name, "至", month.end.name)
        print("司令", month.commander.name, "月支本气", natal.month.main_stem.stem)
    for match in natal.exposures:
        if match.branch_position == PillarPosition.MONTH:
            print("月支藏干", match.hidden.stem, "透于", match.stem_position)
    for hit in natal.shensha:
        if hit.target == PillarPosition.MONTH:
            print("月柱神煞", hit.star, hit.basis, "见", hit.matched)

    # 按需查看启发式候选和命中条件。
    geju = chart.heuristic_analysis.geju
    if geju.candidate:
        print("候选格局", geju.candidate.value, *geju.basis)

    # 查全年用立春年。年内可能交运，十二节月和大运分段各有自己的起止时刻。
    luck = chart.luck
    print("顺行" if luck.forward else "逆行", "交首运", luck.start_at)
    print("前三步大运", *(cycle.pillar for cycle in luck.major_cycles(count=3)))
    period = luck.period(2008)
    print("流年", period.annual.pillar, "小运", period.annual.minor, "十二流月", *(m.pillar for m in period.months))
    for segment in period.segments:
        active = segment.major_cycle.pillar if segment.major_cycle else segment.phase.value
        print(segment.start_at, "至", segment.end_at, active)

    # 按真实交运时刻判断大运。本例当天从乙酉运进入丙戌运。
    transfer = luck.major_cycle(2).start_at
    if isinstance(transfer, datetime):
        before = chart.at(transfer - timedelta(seconds=1))
        if before.major_cycle:
            print("交运前一秒", before.major_cycle.pillar)
    flow = chart.at(transfer)
    if flow.major_cycle:
        print("交运当秒", flow.major_cycle.pillar, "流年流月流日流时", flow.pillars)
    for event in flow.relations(through=PillarPosition.FLOW_YEAR):
        print(event.name, "、".join(f"{p.position.value}({p.value})" for p in event.participants))


if __name__ == "__main__":
    main()
