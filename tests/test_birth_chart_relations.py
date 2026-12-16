import unittest
from datetime import datetime
from itertools import combinations_with_replacement

from divicast.birth_chart import BirthChart, Gender
from divicast.birth_chart.relations import NATAL_POSITIONS, PillarPosition, find_relations
from divicast.entities.ganzhi import Dizhi, Tiangan


def _relations(
    year: tuple[Tiangan, Dizhi],
    month: tuple[Tiangan, Dizhi],
    day: tuple[Tiangan, Dizhi],
    hour: tuple[Tiangan, Dizhi],
):
    cols = dict(zip(NATAL_POSITIONS, (year, month, day, hour), strict=True))
    return find_relations({k: v[0] for k, v in cols.items()}, {k: v[1] for k, v in cols.items()})


class TestBirthChartRelations(unittest.TestCase):
    def test_relation_events_support_multi_party_relations(self):
        relations = _relations(
            year=(Tiangan.Jia, Dizhi.Yin),
            month=(Tiangan.Ji, Dizhi.Wu),
            day=(Tiangan.Bing, Dizhi.Xu),
            hour=(Tiangan.Geng, Dizhi.Hai),
        )

        sanhe = next(event for event in relations if event.name == "地支三合")
        self.assertEqual("合", str(sanhe.pattern.relation_type))
        self.assertEqual("火", str(sanhe.element))
        self.assertEqual(
            [PillarPosition.YEAR, PillarPosition.MONTH, PillarPosition.DAY],
            [item.position for item in sanhe.participants],
        )

        tiangan_he = next(event for event in relations if event.name == "天干五合")
        self.assertEqual("土", str(tiangan_he.element))
        self.assertEqual(
            [PillarPosition.YEAR, PillarPosition.MONTH], [item.position for item in tiangan_he.participants]
        )

        self.assertEqual(sanhe.values, (Dizhi.Yin, Dizhi.Wu, Dizhi.Xu))

    def test_he_only_reports_the_element(self):
        chart = BirthChart.from_normalized_time(datetime(1990, 8, 15, 14, 30), Gender.Male)
        events = chart.report().to_dict()["natal"]["relations"]
        expected = {"天干五合": "木", "地支六合": "土"}
        self.assertEqual({e["pattern"]: e["element"] for e in events if e["pattern"] in expected}, expected)
        self.assertTrue(all("result" not in e for e in events))

    def test_four_stem_clashes(self):
        for left, right in combinations_with_replacement(Tiangan, 2):
            relations = _relations(
                (left, Dizhi.Zi),
                (right, Dizhi.Chou),
                (left, Dizhi.Yin),
                (right, Dizhi.Mou),
            )
            pair = f"{left}{right}"
            with self.subTest(pair=pair):
                self.assertEqual(any(e.name == "天干冲" for e in relations), pair in ("甲庚", "乙辛", "丙壬", "丁癸"))

    def test_relation_events_support_pair_branch_relations(self):
        relations = _relations(
            year=(Tiangan.Jia, Dizhi.Zi),
            month=(Tiangan.Yi, Dizhi.Mou),
            day=(Tiangan.Bing, Dizhi.Wu),
            hour=(Tiangan.Ding, Dizhi.You),
        )

        indexed = {
            (
                event.name,
                str(event.qualifier) if event.qualifier else None,
                tuple(item.position for item in event.participants),
            )
            for event in relations
        }

        self.assertIn(("地支相刑", "无礼之刑", (PillarPosition.YEAR, PillarPosition.MONTH)), indexed)
        self.assertIn(("地支六冲", None, (PillarPosition.YEAR, PillarPosition.DAY)), indexed)
        self.assertIn(("地支六破", None, (PillarPosition.YEAR, PillarPosition.HOUR)), indexed)

    def test_relation_events_support_three_punishments_and_self_punishment(self):
        sanxing_relations = _relations(
            year=(Tiangan.Jia, Dizhi.Yin),
            month=(Tiangan.Yi, Dizhi.Si),
            day=(Tiangan.Bing, Dizhi.Shen),
            hour=(Tiangan.Ding, Dizhi.Hai),
        )
        sanxing = next(event for event in sanxing_relations if event.name == "地支三刑")
        self.assertEqual("无恩之刑", str(sanxing.qualifier))
        self.assertEqual(
            [PillarPosition.YEAR, PillarPosition.MONTH, PillarPosition.DAY],
            [item.position for item in sanxing.participants],
        )

        zixing_relations = _relations(
            year=(Tiangan.Jia, Dizhi.Chen),
            month=(Tiangan.Yi, Dizhi.Chen),
            day=(Tiangan.Bing, Dizhi.Zi),
            hour=(Tiangan.Ding, Dizhi.Wu),
        )
        zixing = next(event for event in zixing_relations if event.name == "地支自刑")
        self.assertEqual("自刑", str(zixing.qualifier))
        self.assertEqual([PillarPosition.YEAR, PillarPosition.MONTH], [item.position for item in zixing.participants])
