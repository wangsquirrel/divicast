"""从铜钱记录导出六爻标准报告。标准输出只有一份 JSON，可直接保存到文件。"""

from datetime import datetime

from divicast.sixline import DivinatorySymbol


def main() -> None:
    # 已换算为北京时间。六次铜钱的字面数对应标准爻值 6、7、8、9、6、7。
    chart = DivinatorySymbol.from_coin_counts([3, 2, 1, 0, 3, 2], coin_side="text", now=datetime(2026, 6, 8, 23, 30))

    # 程序内取字典用 report.to_dict()。已选定用神时可传 chart.report(yongshen=...)。
    report = chart.report()
    print(report.to_json(indent=2))


if __name__ == "__main__":
    main()
