"""使用公开 Python 接口读取原局、运程和指定时刻的排盘。"""

from datetime import datetime

from divicast.birth_chart import (
    BirthChart,
    BirthChartRules,
    Gender,
    LuckStartMethod,
    MinorFortuneMethod,
    MonthCommanderMethod,
    PillarPosition,
)


def main() -> None:
    rules = BirthChartRules(
        luck_start_method=LuckStartMethod.TYME_SECONDS,
        minor_fortune=MinorFortuneMethod.HOUR_PILLAR,
        month_commander=MonthCommanderMethod.SAN_MING_TONG_HUI,
    )
    chart = BirthChart.from_normalized_time(datetime(1990, 8, 15, 14, 30), Gender.Male, rules=rules)
    natal = chart.natal
    print("四柱", natal.pillars, "日主", natal.day_master)
    month = natal.solar_month
    print("节月", month.start.name, month.start.at, "至", month.end.name, month.end.at)
    print("月支本气", natal.month.main_stem.stem, natal.month.main_stem.ten_god)
    if month.commander:
        print("分日司令", month.commander.name, month.commander.method)
    for match in natal.exposures:
        print(
            "透干",
            match.branch_position,
            match.branch,
            match.hidden.role,
            match.hidden.stem,
            "透于",
            match.stem_position,
        )
    for hit in natal.shensha:
        if hit.target == PillarPosition.MONTH:
            print("月柱", hit.star, hit.basis, "见", hit.matched)

    luck = chart.luck
    print("顺行" if luck.forward else "逆行", "取节", luck.selected_jie.name, "交首运", luck.start_at)
    for cycle in luck.major_cycles(count=3):
        print("大运", cycle.number, cycle.pillar, cycle.start_at, "至", cycle.end_at)

    flow = chart.at(datetime(2025, 3, 4, 12))
    if flow.major_cycle:
        print("当前大运", flow.major_cycle.pillar.ganzhi, flow.major_cycle.pillar.ten_god)
    print("流年、流月、流日、流时", flow.pillars, "小运", flow.minor)
    for event in flow.relations(through=PillarPosition.FLOW_YEAR):
        print(event.name, "、".join(f"{p.position.value}({p.value})" for p in event.participants))

    print("月柱摘要", natal.month.to_dict(include={"ganzhi", "ten_god"}))
    for segment in luck.period(2008).segments:
        if segment.major_cycle:
            print("年内大运", segment.start_at, "至", segment.end_at, segment.major_cycle.pillar.ganzhi)


if __name__ == "__main__":
    main()
