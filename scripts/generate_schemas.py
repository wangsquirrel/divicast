"""从报告的 Pydantic 模型生成随包发布的 JSON Schema。"""

import json
from pathlib import Path

from divicast.birth_chart import BirthChartReport
from divicast.sixline import SixLineReport, StandardDivinatorySymbolOutput


def main() -> None:
    package = Path(__file__).resolve().parents[1] / "src" / "divicast"
    schemas = {
        "birth_chart/schema.json": BirthChartReport.json_schema(),
        "sixline/schema.json": SixLineReport.json_schema(),
        # 历史存档使用旧版读取模型的校验规则。
        "sixline/legacy_schema.json": StandardDivinatorySymbolOutput.model_json_schema(),
    }
    for path, schema in schemas.items():
        (package / path).write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
