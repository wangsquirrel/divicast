"""从时间和铜钱记录起卦，再用一则月日古例查动化、飞伏和用神。"""

from datetime import datetime

from divicast.entities.ganzhi import Dizhi
from divicast.sixline import (
    DivinatorySymbol,
    MonthDay,
    SixLineRules,
    TimeContext,
    plain_draw_divination,
    rich_draw_divination,
)


def main() -> None:
    # 每次投三枚，从初爻到上爻记录字面数。若记录背面数，用 coin_side="back"。
    at = TimeContext.from_local_time(datetime(2026, 6, 8, 23, 30), timezone="Asia/Shanghai")
    chart = DivinatorySymbol.from_coin_counts(
        [3, 2, 1, 0, 3, 2], coin_side="text", now=at, rules=SixLineRules(day_rollover="23:00")
    )
    print("起卦时间", chart.cast_at, "四柱", chart.bazi, "标准爻值", chart.line_values)
    print(chart.origin.full_name, "之", chart.variant.full_name, "本卦宫", chart.origin.palace)
    print("世应", chart.subject.position, chart.object.position, "动位", chart.moving_positions)
    rich_draw_divination(chart)  # 直接在终端绘制
    for group in chart.relations.groups:
        print(group.kind, "、".join(f"{p.source}{p.position or ''}{p.branch}" for p in group.participants))

    # 只记月支、日柱和卦名时，无须补填公历日期。
    record = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=MonthDay("卯", "丙辰"))
    print(plain_draw_divination(record))  # 返回可保存的纯文本
    print("月建", record.month_branch, "日辰", record.day_branch, "旬空", *record.kongwang)
    # 本爻和化爻分别导出。动化记录保留两端的爻位引用和作用关系。
    line_fields = {"ganzhi", "relative"}
    for change in record.changes:
        print(f"第{change.position}爻", change.origin.to_dict(include=line_fields))
        print("化爻", change.transformed.to_dict(include=line_fields))
        print("动化", change.to_dict(include={"back": {"element"}, "progression": True}))

    # line(2) 即 lines[1]。静爻也有之卦同位 variant，只有明动才有 transformed。
    second = record.line(2)
    print("二爻", second.liushen, second.origin.ganzhi, "之卦同位", second.variant.ganzhi)
    assert second.transformed is None
    hidden = second.origin.fushen
    if hidden and second.flying_to_hidden:
        print("伏神", hidden.ganzhi, hidden.relative, "来源", hidden.source_hexagram)
        print("飞神对伏神", second.flying_to_hidden.element)
        for star in record.shensha:
            if hidden.point in star.hits:
                print("临伏神", star.star, "按", star.basis, star.reference, "取", *star.branches)

    # 初爻化卯、二爻伏寅。通过命中位置找回实际的爻，保留化爻和伏神的区别。
    for hit in record.matching_lines(Dizhi.Mou, Dizhi.Yin):
        line = record.resolve_line(hit)
        print(hit.source, hit.position, line.ganzhi, "日冲", line.is_day_clash, "月破", line.is_month_break)
        if line.zhi == Dizhi.Mou:  # 本例由调用者指定卯木为用
            roles = record.for_yongshen(hit)
            print("原神五行", roles.yuanshen.element, "忌神五行", roles.jishen.element)
            report = record.report(yongshen=hit)
            print("用神与动位", report.to_dict(include={"moving_positions", "yongshen"}))

    # 只取单爻也能直接导出。下面从整盘中取六个本爻的干支和六亲。
    print("二爻本爻", second.origin.to_dict(include={"ganzhi", "relative", "is_void"}))
    fields = {"lines": {"__all__": {"position": True, "origin": {"ganzhi", "relative"}}}}
    print("六爻简表", record.report().to_json(include=fields))


if __name__ == "__main__":
    main()
