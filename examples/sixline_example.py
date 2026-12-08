import datetime

from divicast.sixline import DivinatorySymbol, plain_draw_divination, rich_draw_divination, to_standard_format

# 显式传入起卦时间。
# 传入时间必须是调用方已经归一化好的排盘时间，并且必须是 naive datetime。
d = DivinatorySymbol.from_line_values(
    [7, 9, 6, 7, 6, 6],
    now=datetime.datetime(2024, 6, 11, 14, 5, 0),
    calc_rules={"zi_hour": "default_next_day"},
)

# 用字面枚数录入同一组爻值可调用 DivinatorySymbol.from_coin_counts([2, 0, 3, 2, 3, 3], coin_side="text")。
# 需要随机起卦时调用 DivinatorySymbol.cast_random()。省略 now 时使用当前北京时间（UTC+08:00）。

rich_draw_divination(d)
print(plain_draw_divination(d))

print(to_standard_format(d).model_dump_json(exclude_none=True))
# print(to_standard_format(d).model_json_schema())
