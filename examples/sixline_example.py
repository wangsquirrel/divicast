"""导出有完整时间和四柱的六爻标准报告。标准输出只有一份 JSON。"""

from datetime import datetime

from divicast.sixline import DivinatorySymbol, to_standard_format


def main() -> None:
    # 已换算为北京时间。六次铜钱的字面数对应标准爻值 6、7、8、9、6、7。
    chart = DivinatorySymbol.from_coin_counts([3, 2, 1, 0, 3, 2], coin_side="text", now=datetime(2026, 6, 8, 23, 30))

    # 现行六爻报告使用 Pydantic。程序内取字典用 report.model_dump(mode="json")。
    report = to_standard_format(chart)
    print(report.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
