import datetime

from divicast.birth_chart import BirthChart, Gender
from divicast.birth_chart.output import plain_draw_chart, to_standard_format

# 已归一化的无时区钟面。原始出生记录可用 from_local_time 并指定 timezone。
bc = BirthChart.from_normalized_time(datetime.datetime(1990, 8, 15, 14, 30), Gender.Male)

# 打印命盘
plain_draw_chart(bc)

# 目标时间同样必须与出生时间使用同一排盘时间口径。
target_dt = datetime.datetime(2025, 3, 4, 12, 0, 0)

# 输出标准格式 JSON
print("\n=== 标准 JSON 输出 ===")
standard_output = to_standard_format(bc, target_dt)
print(standard_output.model_dump_json(exclude_none=True, indent=2))

# 输出 JSON Schema
print("\n=== JSON Schema ===")
print(standard_output.model_json_schema())
