"""Public consumers of the 1.1 JSON contract."""

import json
import unittest
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from importlib.resources import files
from itertools import pairwise, product

from jsonschema import Draft202012Validator, FormatChecker
from pydantic import BaseModel, Field

from divicast import __version__
from divicast.birth_chart import (
    BirthChart,
    BirthChartReport,
    BirthChartRules,
    FlowRelations,
    Gender,
    JulianLeapTime,
    MajorCycle,
    PillarDetails,
    PillarPosition,
    TargetFlowDetails,
)
from divicast.birth_chart.serialization import Serializable, computed_property

BIRTH = datetime(1990, 8, 15, 14)
TRANSFER = datetime(2008, 7, 3, 16, 56)
TICK = timedelta(microseconds=1)


class Consumer(BaseModel):
    title: str
    natal_month: PillarDetails = Field(serialization_alias="birth_month")
    current: MajorCycle | None


@dataclass(frozen=True, slots=True)
class PrivateExample(Serializable):
    flow: TargetFlowDetails
    _cache: int = 1

    @computed_property
    def _internal(self) -> int:
        raise AssertionError("private properties must not be evaluated")

    @computed_property
    def label(self) -> str:
        return "时点"


class Wrapper(BaseModel):
    rows: tuple[PrivateExample, ...]


class TestSerializable(unittest.TestCase):
    def setUp(self):
        self.chart = BirthChart.from_normalized_time(BIRTH, Gender.Male)

    def test_private_fields_never_leave_nested_values(self):
        flow = self.chart.at(TRANSFER)
        wrapper = Wrapper(rows=(PrivateExample(flow),))
        for payload in (
            flow.to_json(),
            wrapper.model_dump_json(),
            json.dumps(wrapper.model_json_schema(mode="serialization")),
        ):
            for key in ("_natal", "_cache", "_internal"):
                self.assertNotIn(f'"{key}"', payload)
        self.assertEqual(flow.to_dict(include={"_natal", "phase"}), {"phase": "major"})
        self.assertEqual(wrapper.rows[0].to_dict(include={"_cache", "label", "_internal"}), {"label": "时点"})
        self.assertEqual(
            flow.relations(PillarPosition.FLOW_YEAR),
            self.chart.report(TRANSFER, relations_through=PillarPosition.FLOW_YEAR).flow.relations,
        )

    def test_nested_projection_and_consumer_schema(self):
        p = self.chart.natal.month
        self.assertEqual(
            p.to_dict(include={"ganzhi": True, "ten_god": True, "hidden_stems": {"__all__": {"stem"}}}),
            {"ganzhi": "甲申", "ten_god": "食神", "hidden_stems": [{"stem": "庚"}, {"stem": "壬"}, {"stem": "戊"}]},
        )
        self.assertNotIn("hidden_stems", json.loads(p.to_json(exclude={"hidden_stems"})))
        self.assertEqual(p.json_schema()["required"], list(p.to_dict()))
        obj = Consumer(title="自定义", natal_month=p, current=None)
        data = obj.model_dump(mode="json", by_alias=True)
        self.assertEqual(data, {"title": "自定义", "birth_month": p.to_dict(), "current": None})
        Draft202012Validator(Consumer.model_json_schema(mode="serialization")).validate(data)
        projected = self.chart.report(TRANSFER, cycle_count=2).to_dict(
            include={"luck": {"major_cycles": {"__all__": {"number": True, "pillar": {"ganzhi"}}}}}
        )
        self.assertEqual(
            projected,
            {
                "luck": {
                    "major_cycles": [
                        {"number": 1, "pillar": {"ganzhi": "乙酉"}},
                        {"number": 2, "pillar": {"ganzhi": "丙戌"}},
                    ]
                }
            },
        )

    def test_independent_values_match_their_schema(self):
        n, l = self.chart.natal, self.chart.luck
        for value in (
            self.chart.birth,
            self.chart.rules,
            n,
            n.month,
            n.month.main_stem,
            n.solar_month,
            n.shensha[0],
            n.roots[0],
            n.elements[0],
            n.relations[0],
            n.relations[0].participants[0],
            l.start,
            l.annual(2008),
            l.major_cycle(2),
            l.childhood_years()[0],
            l.flow_months(2008)[0],
            self.chart.at(TRANSFER),
            l.period(2008),
            self.chart.heuristic_analysis,
        ):
            with self.subTest(type=type(value).__name__):
                data = value.to_dict()
                self.assertEqual(json.loads(value.to_json(indent=2)), data)
                Draft202012Validator(value.json_schema(), format_checker=FormatChecker()).validate(data)

    def test_exported_computed_fields_follow_the_pillar(self):
        p = self.chart.natal.month
        data = json.loads(p.to_json())
        self.assertEqual(data["ganzhi"], data["gan"] + data["zhi"])
        self.assertEqual(data["nayin"], str(p.nayin))
        self.assertEqual(data["xun_void"], list(map(str, p.xun_void)))


class TestReports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart = BirthChart.from_normalized_time(BIRTH, Gender.Male)
        cls.schema = BirthChartReport.json_schema()
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema, format_checker=FormatChecker())

    def test_bundled_schema(self):
        file = files("divicast.birth_chart") / "schema.json"
        self.assertEqual(json.loads(file.read_text(encoding="utf-8")), self.schema)
        self.assertEqual(self.schema, BirthChartReport.model_json_schema(mode="serialization"))

    def check_report(self, report):
        data = report.to_dict()
        self.validator.validate(data)
        self.assertEqual(json.loads(report.to_json()), data)
        return data

    def test_cached_scores_are_read_only_and_exports_are_independent(self):
        chart = BirthChart.from_normalized_time(BIRTH, Gender.Male)
        report = chart.report(include_analysis=True)
        expected = report.to_dict()
        for analysis in (chart.heuristic_analysis, report.heuristic_analysis):
            for mapping, key in (
                (analysis.wuxing.items, "木"),
                (analysis.ten_god.scores, "比肩"),
                (analysis.ten_god.family_scores, "比劫"),
            ):
                with self.subTest(key=key):
                    with self.assertRaises(TypeError):
                        mapping[key] = 9999
                    with self.assertRaises(AttributeError):
                        mapping.clear()
        exported = report.to_dict()["heuristic_analysis"]
        exported["wuxing"]["items"].clear()
        exported["ten_god"]["scores"]["比肩"] = 9999
        exported["ten_god"]["family_scores"].clear()
        self.assertEqual(self.check_report(chart.report(include_analysis=True)), expected)
        self.assertEqual(deepcopy(report).to_dict(), expected)
        self.assertEqual(report.model_copy(deep=True).to_dict(), expected)
        self.assertEqual(
            report.to_dict(include={"heuristic_analysis": {"wuxing": {"items": {"木": {"percentage"}}}}}),
            {"heuristic_analysis": {"wuxing": {"items": {"木": {"percentage": 13.63}}}}},
        )

    def test_relation_scope_matches_python_queries_and_schema(self):
        flow = self.chart.at(TRANSFER)
        allowed = {"major", "flow_year", "flow_month", "flow_day", "flow_hour"}
        scope_schema = FlowRelations.json_schema()
        self.assertEqual(set(scope_schema["properties"]["through"]["enum"]), allowed)
        for position in PillarPosition:
            with self.subTest(position=position):
                if position.value in allowed:
                    report = self.chart.report(TRANSFER, relations_through=position)
                    self.assertEqual(report.flow.relations, flow.relations(position))
                    self.assertEqual(self.check_report(report)["flow"]["relations"]["through"], position.value)
                else:
                    with self.assertRaises(ValueError):
                        flow.relations(position)
                    with self.assertRaises(ValueError):
                        self.chart.report(TRANSFER, relations_through=position)
                    with self.assertRaises(ValueError):
                        FlowRelations(position, ())
                    payload = self.chart.report(TRANSFER).to_dict()
                    payload["flow"]["relations"]["through"] = position.value
                    self.assertFalse(self.validator.is_valid(payload))

    def test_all_section_combinations(self):
        base = {"schema_version", "library_version", "birth", "rules", "natal"}
        # The cycle and year sections each have three states: absent, basic, detailed.
        for flags in product((False, True), range(3), range(3), (False, True)):
            at, luck, year, analysis = flags
            with self.subTest(flags=flags):
                result = self.chart.report(
                    TRANSFER if at else None,
                    cycle_count=3 if luck else None,
                    flow_year=2026 if year else None,
                    include_cycle_relations=luck == 2,
                    include_month_relations=year == 2,
                    include_analysis=analysis,
                )
                d = self.check_report(result)
                extra = {
                    key
                    for key, enabled in zip(("flow", "luck", "period", "heuristic_analysis"), flags, strict=True)
                    if enabled
                }
                self.assertEqual(set(d), base | extra)
                self.assertEqual(d["schema_version"], "1.1")
                if luck:
                    self.assertEqual({"relations" in c for c in d["luck"]["major_cycles"]}, {luck == 2})
                if year:
                    self.assertEqual({"segments" in m for m in d["period"]["months"]}, {year == 2})
                self.assertEqual(d["library_version"], __version__)
                self.assertEqual(d["rules"], BirthChartRules().to_dict())
                self.assertIsNone(d["rules"]["month_commander"])
                self.assertIsNone(d["birth"]["time_context"])
                if at and year:
                    self.assertEqual((result.flow.flow_year, result.period.annual.year), (2008, 2026))

    def test_whole_period_uses_real_transfer_instants(self):
        p = self.chart.luck.period(2008)
        first, second = p.segments
        self.assertEqual(p.start_at, datetime(2008, 2, 4, 19, 0, 24))
        self.assertEqual(p.end_at, datetime(2009, 2, 4, 0, 49, 48))
        self.assertEqual(
            (first.start_at, first.end_at, second.start_at, second.end_at), (p.start_at, TRANSFER, TRANSFER, p.end_at)
        )
        self.assertEqual((str(first.major_cycle.pillar), str(second.major_cycle.pillar)), ("乙酉", "丙戌"))
        self.assertEqual(second.major_cycle.end_at, datetime(2018, 7, 3, 16, 56))
        for part in p.segments:
            for dt in (part.start_at, part.end_at - TICK):
                f = self.chart.at(dt)
                self.assertEqual(f.major_cycle, part.major_cycle)
                self.assertEqual(f.relations(PillarPosition.FLOW_YEAR), part.relations)
        self.assertEqual(p.months[0].start.at, p.start_at)
        self.assertEqual(p.months[-1].end.at, p.end_at)
        self.assertEqual(len(p.months), 12)
        for left, right in pairwise(p.months):
            self.assertEqual(left.end, right.start)

    def test_nested_relations_match_independent_queries_and_projections(self):
        dt = datetime(2026, 3, 10, 12)
        report = self.chart.report(
            dt, cycle_count=4, flow_year=2026, include_cycle_relations=True, include_month_relations=True
        )
        data = self.check_report(report)
        period = self.chart.luck.period(2026, include_month_relations=True)
        self.assertEqual(report.period, period)
        self.assertEqual(report.flow.relations, period.months[1].segments[0].relations)
        self.assertEqual(report.luck.major_cycles[2].relations, self.chart.at(dt).relations(PillarPosition.MAJOR))
        for cycle in (
            data["flow"]["major_cycle"],
            data["flow"]["next_major_cycle"],
            data["period"]["segments"][0]["major_cycle"],
            data["period"]["months"][1]["segments"][0]["major_cycle"],
        ):
            self.assertNotIn("relations", cycle)
            self.assertEqual(set(cycle["pillar"]), set(data["natal"]["pillars"]["day"]))
        for value in (
            report.luck.major_cycles[2],
            period.months[1],
            period.months[1].segments[0],
            report.flow.relations,
            report.flow.relations.comparison,
            report.flow.relations.comparison.changes[0],
            report.flow.relations.pillar_matches[0],
            report.flow.relations.pillar_matches[0].participants[0],
        ):
            with self.subTest(value=type(value).__name__):
                document = json.loads(value.to_json())
                self.assertEqual(value.to_dict(), document)
                Draft202012Validator(value.json_schema()).validate(document)
        self.assertEqual(report.flow.relations.to_dict(include={"direct", "background", "direct_matches"}), {})
        event_mask = {"relations": {"comparison": {"changes": {"__all__": {"kind"}}}}}
        projected = report.to_dict(include={"period": {"months": {1: {"segments": {0: event_mask}}}}})
        self.assertEqual(
            projected["period"]["months"][0]["segments"],
            [
                {"relations": {"comparison": {"changes": [{"kind": "completed"}]}}},
            ],
        )
        self.assertEqual(
            report.luck.major_cycles[2].to_dict(exclude={"relations"}),
            self.chart.luck.major_cycle(3).to_dict(),
        )

    def test_schema_rejects_invalid_relation_contexts(self):
        data = self.chart.report(
            datetime(2026, 3, 10, 12),
            cycle_count=3,
            flow_year=2026,
            include_cycle_relations=True,
            include_month_relations=True,
        ).to_dict()
        cycle = data["luck"]["major_cycles"][2]
        for path, bad in (
            ("schema_version", "1.0"),
            ("luck.major_cycles.0.relations", None),
            ("luck.major_cycles.0.relations.through", "flow_year"),
            ("flow.major_cycle", cycle),
            ("flow.next_major_cycle", cycle),
            ("period.segments.0.major_cycle", cycle),
            ("period.months.1.segments.0.major_cycle", cycle),
            ("period.segments.0.relations.comparison.against", "natal"),
            ("period.months.1.segments", None),
            ("period.months.1.segments", []),
            ("period.months.1.segments", data["period"]["segments"]),
            ("period.segments", data["period"]["months"][1]["segments"]),
            ("flow.relations.direct", []),
            ("flow.relations.comparison", None),
            ("flow.relations.comparison.against", "major"),
            ("flow.relations.comparison.changes.0.kind", "expanded"),
            ("flow.relations.pillar_matches.0.participants.0.value", "壬"),
            ("flow.relations.pillar_matches.0.participants", []),
        ):
            with self.subTest(path=path):
                changed = deepcopy(data)
                node = changed
                *keys, last = path.split(".")
                for key in keys:
                    node = node[int(key) if isinstance(node, list) else key]
                node[last] = bad
                self.assertFalse(self.validator.is_valid(changed))

    def test_month_and_year_recompute_in_the_selected_scope(self):
        dt = datetime(2026, 3, 10, 12)
        yr = self.chart.report(dt, relations_through=PillarPosition.FLOW_YEAR).flow
        mo = self.chart.report(dt).flow
        self.assertEqual((yr.relations.through, mo.relations.through), ("flow_year", "flow_month"))
        year_event = next(e for e in yr.relations.events if e.name == "地支拱合")
        month_event = next(e for e in mo.relations.events if e.name == "地支三合")
        self.assertEqual(str(year_event.missing_branch), "卯")
        self.assertNotIn(year_event, mo.relations.events)
        self.assertEqual(
            month_event.to_dict()["participants"],
            [
                {"position": "hour", "value": "未"},
                {"position": "major", "value": "亥"},
                {"position": "flow_month", "value": "卯"},
            ],
        )

    def test_all_columns_reuse_complete_pillar(self):
        data = self.chart.report(TRANSFER, cycle_count=2, flow_year=2008).to_dict()
        keys = set(self.chart.natal.month.to_dict())

        def check(node):
            if isinstance(node, dict):
                if "ganzhi" in node:
                    self.assertEqual(set(node), keys)
                    self.assertEqual(node["ganzhi"], node["gan"] + node["zhi"])
                    self.assertEqual(node["hidden_stems"][0]["role"], "本气")
                    self.assertEqual(len(node["xun_void"]), 2)
                    return 1
                return sum(check(x) for x in node.values())
            if isinstance(node, list):
                return sum(check(x) for x in node)
            return 0

        self.assertEqual(check(data), 4 + 2 + 2 * 9 + 7 + 2 + 2 + 12)
        self.assertNotIn("annual_details", data["luck"]["major_cycles"][0])

    def test_birth_and_transfer_are_independent_boundaries(self):
        for year, expected in ((1990, ["before_birth", "childhood"]), (1998, ["childhood", "major"])):
            p = self.chart.luck.period(year)
            self.assertEqual([s.phase for s in p.segments], expected)
        birth = datetime(2026, 2, 4, 4, 1, 8, 500000)
        c = BirthChart.from_normalized_time(
            birth, Gender.Female, rules=BirthChartRules(luck_start_method="lunar_minutes")
        )
        data = self.check_report(c.report(birth, cycle_count=1, flow_year=2025))
        self.assertEqual(data["luck"]["childhood"], [])
        self.assertEqual([s["phase"] for s in data["period"]["segments"]], ["before_birth", "major"])
        self.assertEqual(data["period"]["segments"][1]["start_at"], birth.isoformat())
        self.assertEqual(data["period"]["annual"]["table_age"], 0)

    def test_zone_and_historical_boundaries(self):
        chart = BirthChart.from_local_time(BIRTH, Gender.Male, timezone="Asia/Shanghai")
        data = self.check_report(chart.report(datetime(2008, 7, 3, 8, 56, tzinfo=UTC), flow_year=2008))
        self.assertEqual(data["birth"]["at"], "1990-08-15T14:00:00+09:00")
        self.assertEqual(data["flow"]["major_cycle"]["number"], 1)
        self.assertEqual(data["period"]["segments"][1]["start_at"], "2008-07-08T15:56:00+08:00")
        chart = BirthChart.from_normalized_time(datetime(991, 10, 8, 12), Gender.Female)
        self.assertIsInstance(chart.luck.start_at, JulianLeapTime)
        data = self.check_report(chart.report(chart.luck.start_at, cycle_count=2, flow_year=1000))
        self.assertEqual(
            data["luck"]["start"]["start_at"],
            {"calendar": "julian", "year": 1000, "month": 2, "day": 29, "clock": "10:12:00"},
        )

    def test_invalid_options(self):
        for args in (
            {"cycle_count": 0},
            {"cycle_count": True},
            {"flow_year": 1989},
            {"flow_year": 9999},
            {"flow_year": False},
            {"relations_through": "flow_month"},
            {"include_analysis": 1},
            {"include_cycle_relations": True},
            {"include_month_relations": True},
            {"cycle_count": 1, "include_cycle_relations": 1},
            {"flow_year": 2008, "include_month_relations": "true"},
        ):
            with self.subTest(args=args), self.assertRaises((TypeError, ValueError)):
                self.chart.report(**args)
        with self.assertRaises(ValueError):
            self.chart.report(TRANSFER, relations_through=PillarPosition.DAY)

    def test_schema_rejects_contradictory_output_shapes(self):
        natal = self.chart.report().to_dict()
        full = self.chart.report(TRANSFER, flow_year=2008).to_dict()
        child = self.chart.report(self.chart.luck.start_at - TICK).to_dict()
        before = self.chart.report(BIRTH - TICK).to_dict()
        disabled = (
            BirthChart.from_normalized_time(BIRTH, Gender.Male, rules=BirthChartRules(minggua=None, minggong=None))
            .report()
            .to_dict()
        )
        local = (
            BirthChart.from_local_time(
                BIRTH,
                Gender.Male,
                timezone="Asia/Shanghai",
                day_hour_basis="apparent_solar",
                longitude=121.47,
                rules=BirthChartRules(month_commander="san_ming_tong_hui"),
            )
            .report()
            .to_dict()
        )
        for sample, path, replacement in (
            (natal, "schema_version", "0.9"),
            (natal, "rules.tianyi", ...),
            (natal, "natal.pillars.month.ganzhi", "甲丑"),
            (natal, "natal.pillars.day.xun_void", ["申", "申"]),
            (natal, "birth.time_context", local["birth"]["time_context"]),
            (natal, "natal.solar_month.commander", local["natal"]["solar_month"]["commander"]),
            (natal, "luck", None),
            (full, "flow._natal", {}),
            (full, "flow.major_cycle", None),
            (full, "period.months", []),
            (full, "period.segments.0.relations.through", "flow_day"),
            (full, "natal.relations.0.participants.0.value", "子"),
            (child, "flow.major_cycle", full["flow"]["major_cycle"]),
            (before, "flow.minor", child["flow"]["minor"]),
            (disabled, "natal.minggong", "甲子"),
            (disabled, "natal.minggua", "坎"),
            (local, "birth.time_context.longitude", None),
        ):
            with self.subTest(path=path):
                data = deepcopy(sample)
                node = data
                *keys, last = path.split(".")
                for key in keys:
                    node = node[int(key) if isinstance(node, list) else key]
                if replacement is ...:
                    del node[last]
                else:
                    node[last] = replacement
                self.assertFalse(self.validator.is_valid(data))
