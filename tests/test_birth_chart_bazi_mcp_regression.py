import json
import unittest
from copy import deepcopy
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

from divicast.birth_chart.birth import BirthChart
from divicast.entities.misc import Gender

FIXTURE_PATH = Path(__file__).with_name("fixtures") / "bazi_mcp_goldens.json"
EXPECTED_CATEGORIES = {
    "lichun_boundary",
    "solar_term_boundary",
    "zi_hour",
    "leap_month",
    "fortune_direction",
}

# 外部样本把三奇统一放在日柱。保留原始快照，只为这两盘补上同样参与甲戊庚的柱位。
ADDITIONAL_SANQI_PILLARS = {
    "term_清明_pre": ("year", "hour"),  # 甲丁戊庚
    "term_清明_post": ("year", "month", "hour"),  # 甲戊戊庚，两个戊都能参与
}


def _normalize_actual_output(dt: datetime, gender_value: int) -> dict:
    """保持外部样本原样，测试端将 1.0 字段映射回参考表各格。"""
    gender = Gender.Male if gender_value == 1 else Gender.Female
    report = BirthChart.from_normalized_time(dt, gender).report(cycle_count=10).to_dict()
    natal, birth, luck = report["natal"], report["birth"], report["luck"]
    four = natal["pillars"]
    start = datetime.fromisoformat(luck["start"]["start_at"])
    return {
        "personal_info": {
            "gregorian_birth": birth["at"],
            "lunar_birth": birth["lunar_date"],
            "gender": birth["gender"],
            "zodiac": birth["zodiac"],
        },
        "natal_chart": {
            "day_master": natal["day_master"],
            "day_master_element": four["day"]["gan_element"],
            "day_master_yinyang": four["day"]["gan_yinyang"],
            "conception_pillar": natal["taiyuan"],
            "fetal_breath": natal["taixi"],
            "body_pillar": natal["shengong"],
            "life_pillar": natal["minggong"],
            "four_pillars": {
                key: {
                    "pillar": col["ganzhi"],
                    "heavenlyStem": {
                        "name": col["gan"],
                        "element": col["gan_element"],
                        "yinYang": col["gan_yinyang"],
                        "tengod": col["ten_god"],
                    },
                    "earthlyBranch": {
                        "name": col["zhi"],
                        "element": col["zhi_element"],
                        "yinYang": col["zhi_yinyang"],
                        "hiddenStems": [
                            {
                                "name": h["stem"],
                                "element": h["element"],
                                "yinYang": h["yinyang"],
                                "role": h["role"],
                                "tengod": h["ten_god"],
                            }
                            for h in col["hidden_stems"]
                        ],
                    },
                    "nayin": col["nayin"],
                    "xun": col["xun"],
                    "shensha": [h["star"] for h in natal["shensha"] if h["target"] == key],
                    "forDayMastertwelveLifeStages": col["day_master_stage"],
                    "forPillarStemtwelveLifeStages": col["self_stage"],
                    "kongwang": ",".join(col["xun_void"]),
                }
                for key, col in four.items()
            },
        },
        "luck_cycles": {
            "start_age": luck["start"]["start_age"],
            "start_date": f"{start.year}-{start.month}-{start.day}",
            "direction": "顺行" if luck["start"]["forward"] else "逆行",
            "major_cycles": [
                {
                    "age_range": row["age_range"],
                    "year_range": row["year_range"],
                    "pillar": row["pillar"]["ganzhi"],
                    "tengod": row["pillar"]["ten_god"],
                }
                for row in luck["major_cycles"]
            ],
        },
    }


def _assert_nested_equal(testcase: unittest.TestCase, expected, actual, path: str):
    if path.endswith("shensha"):
        testcase.assertEqual(set(expected), set(actual), path)
        return
    if isinstance(expected, dict):
        testcase.assertIsInstance(actual, dict, path)
        testcase.assertEqual(set(expected.keys()), set(actual.keys()), path)
        for key in expected:
            _assert_nested_equal(testcase, expected[key], actual[key], f"{path}.{key}" if path else key)
        return
    if isinstance(expected, list):
        testcase.assertIsInstance(actual, list, path)
        testcase.assertEqual(len(expected), len(actual), path)
        for index, (expected_item, actual_item) in enumerate(zip(expected, actual)):
            _assert_nested_equal(testcase, expected_item, actual_item, f"{path}[{index}]")
        return
    testcase.assertEqual(expected, actual, path)


class TestBirthChartBaziMcpRegression(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        cls.fixture = fixture
        cls.samples = fixture["samples"]

    def test_fixture_contract(self):
        self.assertTrue(FIXTURE_PATH.exists())
        self.assertEqual("cantian-ai/bazi-mcp", self.fixture["source"]["repo"])
        self.assertEqual("dev", self.fixture["source"]["branch"])
        self.assertEqual(version("tyme4py"), self.fixture["source"]["tyme4py_version"])
        self.assertEqual(2, self.fixture["source"]["eight_char_provider_sect"])
        self.assertEqual("buildBazi", self.fixture["source"]["seconds_preserved_via"])
        self.assertEqual(self.fixture["sample_count"], len(self.samples))
        self.assertGreaterEqual(len(self.samples), 50)
        self.assertLessEqual(len(self.samples), 100)
        self.assertEqual(EXPECTED_CATEGORIES, {sample["category"] for sample in self.samples})

    def test_standard_output_matches_bazi_mcp_golden_set(self):
        for sample in self.samples:
            expected = deepcopy(sample["expected"])
            for key in ADDITIONAL_SANQI_PILLARS.get(sample["id"], ()):
                shensha = expected["natal_chart"]["four_pillars"][key]["shensha"]
                self.assertNotIn("三奇贵人", shensha)
                shensha.append("三奇贵人")
            with self.subTest(sample=sample["id"], category=sample["category"]):
                dt = datetime.fromisoformat(sample["solar_datetime"])
                actual = _normalize_actual_output(dt, sample["gender"])
                _assert_nested_equal(self, expected, actual, sample["id"])
