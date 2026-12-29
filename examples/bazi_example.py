"""导出八字 1.1 标准报告。标准输出只有一份 JSON，可直接保存到文件。"""

from datetime import datetime

from divicast.birth_chart import (
    BirthChart,
    BirthChartRules,
    Gender,
    MonthCommanderMethod,
    PillarPosition,
)


def main() -> None:
    chart = BirthChart.from_normalized_time(
        datetime(1990, 8, 15, 14),
        Gender.Male,
        rules=BirthChartRules(month_commander=MonthCommanderMethod.SAN_MING_TONG_HUI),
    )

    # 在原局上加时点、大运表和流年。需要启发式评分和格局候选时再传 include_analysis=True。
    report = chart.report(
        target_dt=datetime(2008, 7, 3, 16, 56),  # 指定时刻的流运
        relations_through=PillarPosition.FLOW_YEAR,  # 时点关系只算到流年
        cycle_count=3,  # 首运、童限和前三步大运
        include_cycle_relations=True,  # 大运表中每一步与原局的关系
        flow_year=2008,  # 全年分段和十二节月
        include_month_relations=True,  # 每个节月内按实际交运时刻分段
    )
    print(report.to_json(indent=2))


if __name__ == "__main__":
    main()
