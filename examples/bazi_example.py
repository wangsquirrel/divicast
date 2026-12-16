"""生成八字标准报告。标准输出只含一份合法的 JSON。"""

from datetime import datetime

from divicast.birth_chart import BirthChart, BirthChartRules, Gender, MonthCommanderMethod, PillarPosition


def main() -> None:
    chart = BirthChart.from_normalized_time(
        datetime(1990, 8, 15, 14),
        Gender.Male,
        rules=BirthChartRules(month_commander=MonthCommanderMethod.SAN_MING_TONG_HUI),
    )
    report = chart.report(
        datetime(2008, 7, 3, 16, 56),
        cycle_count=3,
        flow_year=2008,
        relations_through=PillarPosition.FLOW_YEAR,
        include_analysis=True,
    )
    print(report.to_json(indent=2))


if __name__ == "__main__":
    main()
