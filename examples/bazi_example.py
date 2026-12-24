"""导出八字标准报告。标准输出只有一份 JSON，可直接保存到文件。"""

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

    # chart.report() 默认只含版本、出生信息、规则和原局。下面四个章节可按需组合。
    report = chart.report(
        target_dt=datetime(2008, 7, 3, 16, 56),  # 指定时刻的流运
        relations_through=PillarPosition.FLOW_YEAR,  # 时点关系只算到流年
        cycle_count=3,  # 首运、童限和前三步大运
        flow_year=2008,  # 全年分段和十二节月
        include_analysis=True,  # 可选的原局启发式评分和格局候选
    )
    print(report.to_json(indent=2))


if __name__ == "__main__":
    main()
