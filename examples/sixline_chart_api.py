"""用 Python 查询整卦、飞伏、动化、旬空、神煞和指定用神的五行关系。"""

from datetime import datetime

from divicast.entities.ganzhi import Dizhi
from divicast.sixline import (
    DivinatorySymbol,
    MonthDay,
    SixLineRules,
    TimeContext,
    YangrenMethod,
)


def main() -> None:
    chart = DivinatorySymbol.from_hexagrams("天山遁", "天火同人", month_day=MonthDay("卯", "丙辰"))
    print(chart.origin.full_name, "之", chart.variant.full_name)
    print("月建", chart.month_branch, "日柱", chart.day, "旬首", chart.xun_start, "旬空", *chart.kongwang)
    print("世应", chart.subject.position, chart.object.position, "动位", chart.moving_positions)
    for change in chart.changes:
        a, b = change.origin, change.transformed
        print(change.position, a.ganzhi, a.relative, "化", b.ganzhi, b.relative, "化爻对本爻", change.back.element)
    for line in chart.lines:
        hidden = line.origin.fushen
        if hidden and line.flying_to_hidden:
            print(line.position, "伏", hidden.ganzhi, hidden.relative, "来源", hidden.source_hexagram)
            print("飞对伏", line.flying_to_hidden.element, "旬空", hidden.is_void, "月破", hidden.is_month_break)

    # 分别取回初爻化卯和二爻伏寅。指定化卯为用，再查原神。
    changed, hidden = chart.matching_lines(Dizhi.Mou, Dizhi.Yin)
    for hit in (changed, hidden):
        matched = chart.resolve_line(hit)
        print(hit.source, hit.position, matched.ganzhi, matched.relative)
    roles = chart.for_yongshen(changed)
    print("原神五行", roles.yuanshen.element, "对应", [(str(p.source), p.position) for p in roles.yuanshen.hits])

    at = TimeContext.from_local_time(datetime(2026, 2, 4, 4, 5), timezone="Asia/Shanghai")
    chart = DivinatorySymbol.from_numbers(3, 5, now=at, rules=SixLineRules(yangren=YangrenMethod.AFTER_LU))
    print(chart.bazi, "月令起节", chart.solar_month.start if chart.solar_month else None)
    for star in chart.shensha:
        print(
            star.star,
            star.basis,
            star.reference,
            "取",
            *star.branches,
            [(str(p.source), p.position) for p in star.hits],
        )


if __name__ == "__main__":
    main()
