"""Export through the public six-line API. Saved reports are ordinary JSON documents."""

import json
import unittest
import warnings
from copy import deepcopy
from datetime import UTC, datetime, time, timedelta, timezone
from importlib.resources import files
from itertools import product
from unittest.mock import patch

from jsonschema import Draft202012Validator, FormatChecker
from pydantic import BaseModel, TypeAdapter, ValidationError

import divicast
from divicast.birth_chart import JulianLeapTime
from divicast.entities.ganzhi import Dizhi, SixtyJiazi
from divicast.entities.pillars import FourPillars
from divicast.entities.wuxing import Wuxing
from divicast.sixline import (
    DivinatorySymbol,
    HexagramDetails,
    LinePosition,
    MonthDay,
    SixLineReport,
    SixLineRules,
    TimeContext,
)
from tests.sixline_cases import (
    BRANCHES,
    HEXAGRAMS,
    KINSHIPS,
    WITNESSES,
    packed_line,
    reference_cast,
)

AT = datetime(2026, 6, 8, 23, 30)
RECORD = MonthDay("卯", "丙辰")


class Consumer(BaseModel):
    """A caller can embed individual domain values or a full report."""

    original: HexagramDetails
    row: LinePosition
    report: SixLineReport


class TestSixLineReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = SixLineReport.json_schema()
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema, format_checker=FormatChecker())

    def check_report(self, report):
        data = json.loads(report.to_json(indent=2))
        self.assertEqual(data, report.to_dict())
        self.assertEqual(data, report.model_dump(mode="json"))
        self.validator.validate(data)
        self.assertEqual(data["schema_version"], "1.0")
        self.assertEqual(data["library_version"], divicast.__version__)
        return data

    def test_packaged_schema_is_the_serialization_schema(self):
        bundled = json.loads(files("divicast.sixline").joinpath("schema.json").read_text(encoding="utf-8"))
        self.assertEqual(bundled, self.schema)
        self.assertEqual(bundled, SixLineReport.model_json_schema(mode="serialization"))
        self.assertEqual(bundled, TypeAdapter(SixLineReport).json_schema(mode="serialization"))
        self.assertNotIn("_point", self.schema["$defs"]["LineInHexagram"]["properties"])
        self.assertIn("line_type", self.schema["$defs"]["LinePosition"]["required"])

    def test_all_casting_sources_preserve_inputs_and_do_not_draw_again(self):
        text = [3, 2, 1, 0, 3, 2]
        values = [6, 7, 8, 9, 6, 7]
        codes = [0, 1, 2, 3, 0, 1]
        with self.assertWarns(DeprecationWarning):
            old = DivinatorySymbol.create(cnts=codes, now=AT)
        with patch("divicast.sixline.casting.random.randrange", side_effect=[0, 1, 3, 7, 0, 1]):
            coins = DivinatorySymbol.cast_random(now=AT)
        with patch("divicast.sixline.casting.random.randrange", side_effect=[0, 0, 0] * 6):
            yarrow = DivinatorySymbol.cast_yarrow(now=AT)
        cases = [
            (old, "legacy_yaogua", {"values": codes}),
            (DivinatorySymbol.from_line_values(values, now=AT), "line_values", {"values": values}),
            (
                DivinatorySymbol.from_coin_counts(text, coin_side="text", now=AT),
                "coin_counts",
                {"values": text, "coin_side": "text"},
            ),
            (
                DivinatorySymbol.from_coin_counts(codes, coin_side="back", now=AT),
                "coin_counts",
                {"values": codes, "coin_side": "back"},
            ),
            (coins, "random_three_coins", {"values": None, "coin_side": None}),
            (yarrow, "random_yarrow", {"removals": [[9, 8, 8]] * 6}),
            (
                DivinatorySymbol.from_hexagram("夬", moving_lines=[6, 1], now=AT),
                "hexagram",
                {"origin": "夬", "moving_lines": [1, 6], "variant": None},
            ),
            (DivinatorySymbol.from_hexagrams("夬", "姤", now=AT), "hexagrams", {"origin": "夬", "variant": "姤"}),
            (
                DivinatorySymbol.from_numbers(3, 5, now=AT),
                "numbers",
                {"moving_total": 8, "moving_position": 2, "hour_branch": None},
            ),
            (
                DivinatorySymbol.from_numbers(3, 5, add_hour=True, now=AT),
                "numbers",
                {"moving_total": 9, "hour_branch": "子"},
            ),
            (
                DivinatorySymbol.from_numbers(3, 5, moving_number=12, now=AT),
                "numbers",
                {"moving_number": 12, "moving_position": 6},
            ),
            (
                DivinatorySymbol.from_gregorian_time(AT),
                "gregorian_time",
                {"upper_number": 2063, "lower_number": 2093, "at": AT.isoformat()},
            ),
            (DivinatorySymbol.from_meihua_time(datetime(2025, 7, 25, 23)), "meihua_time", {"coin_side": None}),
        ]
        with patch("divicast.sixline.casting.random.randrange", side_effect=AssertionError("redraw")):
            for chart, method, expected in cases:
                with self.subTest(method=method, expected=expected), warnings.catch_warnings():
                    warnings.simplefilter("error")
                    report = chart.report()
                    data = self.check_report(report)
                    self.assertIs(report.casting, chart.casting)
                    self.assertEqual(data["casting"], chart.casting.to_dict())
                    self.assertEqual(data["casting"]["input_format"], method)
                    for key, value in expected.items():
                        self.assertEqual(data["casting"][key], value)
                    self.assertEqual(data["line_values"], list(chart.line_values))
                    self.assertNotIn("yaogua", data)
                    self.assertNotIn("yongshen", data)
                    self.assertEqual("meihua" in data, method == "meihua_time")
                    if method == "meihua_time":
                        self.assertTrue(data["meihua"]["leap_month"])
                        self.assertEqual(data["meihua"]["upper_number"], 13)
                        self.assertEqual(data["meihua"]["lower_number"], 14)
                        self.assertEqual(data["moving_positions"], [data["meihua"]["moving_position"]])
                    # Tagged union projection must keep chinese symbols and respect index filters.
                    fields = {"input_format": True, "values": {0, 1}, "origin": True, "hour_branch": True, "at": True}
                    part = report.to_dict(include={"casting": fields})
                    self.assertEqual(part, {"casting": chart.casting.to_dict(include=fields)})
                    self.assertEqual(json.loads(report.to_json(include={"casting": fields})), part)
                    if method == "coin_counts":
                        self.assertEqual(part["casting"]["values"], expected["values"][:2])
                    if method in ("hexagram", "hexagrams"):
                        self.assertEqual(part["casting"]["origin"], "夬")
                    excluded = report.to_dict(exclude={"casting": {"input_format"}})
                    self.assertEqual(
                        excluded["casting"], {k: v for k, v in data["casting"].items() if k != "input_format"}
                    )

    def test_historical_month_day_and_explicit_pillars(self):
        chart = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=RECORD)
        report = chart.report()
        data = self.check_report(report)
        calendar = data["calendar"]
        self.assertEqual(calendar["pillar_source"], "month_day")
        self.assertEqual((calendar["month_branch"], calendar["day"], calendar["day_branch"]), ("卯", "丙辰", "辰"))
        self.assertEqual((calendar["xun_start"], calendar["kongwang"]), ("甲寅", ["子", "丑"]))
        for key in (
            "cast_at",
            "time_basis",
            "time_context",
            "year",
            "month",
            "hour",
            "day_boundary",
            "solar_month",
            "zi_hour",
        ):
            self.assertIsNone(calendar[key])
        self.assertEqual(data["lines"][1]["origin"]["fushen"]["ganzhi"], "甲寅")
        self.assertEqual(data["lines"][1]["origin"]["fushen"]["source_hexagram"], "乾")
        self.assertIsNone(data["lines"][1]["origin"]["fushen"]["is_object"])
        self.assertEqual(data["transformed_missing_relatives"], ["妻财"])
        pillars = FourPillars(*(SixtyJiazi.parse(s) for s in ("甲子", "丁卯", "丙辰", "庚子")))
        external = DivinatorySymbol.from_hexagrams("遁", "同人", bazi=pillars, now=AT)
        result = self.check_report(external.report())["calendar"]
        self.assertEqual(result["cast_at"], AT.isoformat())
        self.assertEqual(result["pillar_source"], "provided")
        self.assertEqual([result[k] for k in ("year", "month", "day", "hour")], list(map(str, pillars)))
        for k in ("day_boundary", "year_boundary", "month_boundary", "solar_terms", "solar_month", "zi_hour"):
            self.assertIsNone(result[k])
        self.assertEqual(external.shensha, chart.shensha)
        system = DivinatorySymbol.from_hexagram("乾").report()
        self.assertEqual(system.calendar.time_basis, "system_clock_utc8")

    def test_clocks_dst_historical_offsets_and_solar_time(self):
        times = []
        for fold in (0, 1):
            ctx = TimeContext.from_local_time(datetime(2024, 11, 3, 1, 30), timezone="America/New_York", fold=fold)
            c = DivinatorySymbol.from_coin_counts([3, 2, 1, 0, 3, 2], coin_side="text", now=ctx)
            cal = self.check_report(c.report())["calendar"]
            self.assertEqual(cal["time_basis"], "local")
            self.assertEqual(cal["time_context"]["timezone"], "America/New_York")
            self.assertEqual(datetime.fromisoformat(cal["cast_at"]).astimezone(UTC), ctx.instant_utc)
            times.append(cal["time_context"]["instant_utc"])
        self.assertEqual(
            list(map(datetime.fromisoformat, times)), [datetime(2024, 11, 3, h, 30, tzinfo=UTC) for h in (5, 6)]
        )
        for t in (datetime(1898, 9, 7, 22, 59, 30, 123456), datetime(2026, 2, 4, 4, 5)):
            ctx = TimeContext.from_local_time(
                t, timezone="Asia/Shanghai", longitude=87.62, day_hour_basis="apparent_solar"
            )
            cast = DivinatorySymbol.from_gregorian_time(ctx)
            data = self.check_report(cast.report())
            self.assertEqual(datetime.fromisoformat(data["calendar"]["cast_at"]), ctx.instant_utc)
            self.assertEqual(datetime.fromisoformat(data["casting"]["at"]), ctx.instant_utc)
            self.assertEqual(data["calendar"]["time_context"]["pillar_clock"], ctx.pillar_clock.isoformat())
            self.assertEqual(data["calendar"]["time_context"]["day_hour_basis"], "apparent_solar")
            self.assertEqual(data["calendar"]["solar_month"]["start"]["at"], cast.solar_month.start.at.isoformat())

    def test_julian_leap_jie_is_preserved_on_both_sides(self):
        # 交节由 Tyme 给出。起卦时刻可用 datetime 表示，节月边界可能是儒略历专有的 2 月 29 日。
        for year, clock in ((900, time(21, 0, 32)), (1000, time(2, 54, 17))):
            for local in (False, True):
                zone = timezone(timedelta(hours=8)) if local else None
                expected = JulianLeapTime(year, clock.replace(tzinfo=zone))
                for month, day, field in ((2, 18, "end"), (3, 1, "start")):
                    with self.subTest(year=year, local=local, field=field):
                        dt = datetime(year, month, day, 11)
                        at = TimeContext.from_local_time(dt, timezone="Etc/GMT-8") if local else dt
                        chart = DivinatorySymbol.from_hexagram("乾", now=at)
                        report = chart.report()
                        self.assertEqual(report.to_dict(include={"origin"}), {"origin": chart.origin.to_dict()})
                        boundary = getattr(report.calendar.solar_month, field)
                        self.assertEqual(boundary.at, expected)
                        saved = self.check_report(report)["calendar"]["solar_month"]
                        self.assertEqual(
                            saved[field],
                            {
                                "name": "惊蛰",
                                "at": {
                                    "year": year,
                                    "month": 2,
                                    "day": 29,
                                    "calendar": "julian",
                                    "clock": clock.isoformat() + ("+08:00" if local else ""),
                                },
                            },
                        )
                        fields = {"calendar": {"solar_month": {field: {"at": {"calendar", "clock"}}}}}
                        with warnings.catch_warnings():
                            warnings.simplefilter("error")
                            selected = report.to_dict(include=fields)
                            self.assertEqual(json.loads(report.to_json(include=fields)), selected)
                        self.assertEqual(
                            selected["calendar"]["solar_month"][field]["at"],
                            {"calendar": "julian", "clock": saved[field]["at"]["clock"]},
                        )
                        if field == "start":
                            self.assertEqual(saved["current_term"], saved[field])
                        self.assertIsInstance(saved["end" if field == "start" else "start"]["at"], str)

    def test_rules_and_stars(self):
        rules = SixLineRules(day_rollover="00:00", tianyi="geng_chou_wei", yangren="after_lu", earth_growth="fire")
        c = DivinatorySymbol.from_hexagram("乾", now=AT, rules=rules)
        data = self.check_report(c.report())
        self.assertEqual(
            data["rules"],
            {"day_rollover": "00:00", "tianyi": "geng_chou_wei", "yangren": "after_lu", "earth_growth": "fire"},
        )
        self.assertEqual(data["calendar"]["day_boundary"], "00:00")
        self.assertEqual(data["calendar"]["day"], "癸丑")
        self.assertEqual(data["calendar"]["time_basis"], "caller_normalized_naive")
        self.assertEqual(len(data["shensha"]), 13)
        stars = {s["star"]: s for s in data["shensha"]}
        self.assertEqual(stars["阳刃"]["reference"], "癸")
        self.assertEqual(stars["阳刃"]["branches"], ["丑"])
        self.assertEqual(stars["阳刃"]["hits"], [])
        for method, stage in (("water", "帝旺"), ("fire", "胎")):
            other = DivinatorySymbol.from_hexagram(
                "乾", month_day=MonthDay("子", "甲子"), rules=SixLineRules(earth_growth=method)
            )
            self.assertEqual(self.check_report(other.report())["lines"][2]["origin"]["month"]["stage"], stage)
        with self.assertRaises(ValidationError):
            TypeAdapter(SixLineRules).validate_python({"day_rolLover": "00:00"})

    def test_moving_static_and_partial_information(self):
        c = DivinatorySymbol.from_hexagram("乾", moving_lines=[1], now=AT)
        data = self.check_report(c.report())
        self.assertEqual(data["origin"]["full_name"], "乾为天")
        self.assertEqual(data["variant"]["full_name"], "天风姤")
        self.assertEqual(data["origin"]["upper_wuxing"], "金")
        self.assertEqual(data["moving_positions"], [1])
        self.assertEqual([d["position"] for d in data["changes"]], [1])
        self.assertTrue(data["changes"][0]["returns_restraint"])
        self.assertEqual(data["changes"][0]["transformed_point"], {"position": 1, "branch": "丑", "source": "化爻"})
        self.assertEqual(data["lines"][1]["origin"]["ganzhi"], "甲寅")
        self.assertEqual(data["lines"][1]["variant"]["ganzhi"], "辛亥")
        self.assertEqual(data["lines"][1]["variant"]["source"], "之卦静爻同位")
        self.assertFalse(data["lines"][1]["is_changed"])
        self.assertNotIn("change", data["lines"][0])
        self.assertNotIn("transformed", data["changes"][0])
        self.assertEqual(data["body"]["guashen_positions"], [])
        static = self.check_report(DivinatorySymbol.from_hexagram("临", now=AT).report())
        self.assertEqual(static["changes"], [])
        self.assertEqual(static["body"]["guashen_positions"], [3, 4])
        self.assertEqual(static["origin"], static["variant"])
        self.assertFalse(static["relations"]["fuyin"])

    def test_selected_line_keeps_identity_and_can_be_clipped(self):
        c = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=RECORD)
        hits = c.matching_lines(Dizhi.Mou, Dizhi.Yin)
        for use, chosen in [
            (c.subject, c.subject.origin.point),
            (c.subject.origin, c.subject.origin.point),
            (hits[0], hits[0]),
            (c.resolve_line(hits[1]), hits[1]),
            (Wuxing.Wood, None),
        ]:
            report = c.report(yongshen=use)
            saved = self.check_report(report)["yongshen"]
            self.assertIs(report.yongshen.selected, chosen)
            self.assertEqual(saved["relations"], c.for_yongshen(use).to_dict())
            self.assertEqual(saved["selected"], chosen.to_dict() if chosen else None)
            self.assertNotIn("yongshen", c.report().to_dict())
        with self.assertRaises(ValueError):
            c.report(yongshen=c.line(2).variant)
        foreign = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=RECORD)
        with self.assertRaises(ValueError):
            c.report(yongshen=foreign.subject.origin.point)
        self.assertEqual(c.report().to_dict(include={"yongshen"}), {})

    def test_domain_exports_consumer_and_nested_selection(self):
        c = DivinatorySymbol.from_hexagrams("遁", "同人", now=AT)
        report = c.report(yongshen=c.subject)
        self.assertIs(report.lines[0], c.line(1))
        self.assertIs(report.changes[0], c.changes[0])
        self.assertIs(report.shensha[0], c.shensha[0])
        self.assertIs(report.relations, c.relations)
        self.assertIs(report.origin, c.origin)
        self.assertIs(report.rules, c.rules)
        for v in (
            c.rules,
            c.casting,
            c.month_day,
            c.origin,
            c.line(1),
            c.line(1).origin,
            c.line(1).origin.fushen,
            c.changes[0],
            c.changes[0].origin_point,
            c.changes[0].back,
            c.shensha[0],
            c.relations,
            c.relations.lower,
            c.relations.pairs[0],
            c.relations.groups[0],
            c.solar_month,
            c.solar_month.start,
            report.calendar,
            report.body,
            report.yongshen,
            report.yongshen.relations,
            report.yongshen.relations.yongshen,
        ):
            with self.subTest(kind=type(v).__name__):
                payload = json.loads(v.to_json())
                self.assertEqual(payload, v.to_dict())
                Draft202012Validator(v.json_schema()).validate(payload)
        self.assertEqual(c.line(1).origin.to_dict(include={"point", "_point", "ganzhi"}), {"ganzhi": "丙辰"})
        self.assertEqual(c.line(1).to_dict(), report.to_dict()["lines"][0])
        self.assertNotIn('"_point"', report.to_json())
        self.assertNotIn("_actual_lines", report.to_json())
        fields = {
            "lines": {"__all__": {"position": True, "origin": {"ganzhi", "fushen"}}},
            "changes": {0: {"transformed_point": {"branch", "position"}}},
        }
        consumer = Consumer(original=c.origin, row=c.line(1), report=report)
        selected = report.to_dict(include=fields)
        self.assertEqual(selected["lines"][1]["origin"]["fushen"]["ganzhi"], "甲寅")
        self.assertEqual(selected["changes"], [{"transformed_point": {"branch": "卯", "position": 1}}])
        self.assertEqual(json.loads(report.to_json(include=fields)), selected)
        self.assertEqual(consumer.model_dump(mode="json", include={"report": fields}), {"report": selected})
        self.assertEqual(
            report.to_dict(exclude={"shensha", "relations"}).keys(), report.to_dict().keys() - {"shensha", "relations"}
        )
        Draft202012Validator(Consumer.model_json_schema(mode="serialization")).validate(
            json.loads(consumer.model_dump_json())
        )

    def test_every_classical_witness_including_mixed_triples(self):
        self.assertEqual(len({row["id"] for row in WITNESSES["cases"]}), len(WITNESSES["cases"]))
        for row in WITNESSES["cases"]:
            # 《六神章》只记戊子日，遍历十二月支核对不依赖月份的结论。
            months = (row["month"],) if row.get("month") else BRANCHES if row.get("day") else (None,)
            for month in months:
                with self.subTest(witness=row["id"], month=month):
                    self._check_witness(row, month)

    def _check_witness(self, row, month):
        if month is None:
            # 无月日的卦图只对照卦爻，固定测试时间不作为史料。
            c = DivinatorySymbol.from_line_values(row["values"], now=AT)
        else:
            c = DivinatorySymbol.from_line_values(row["values"], month_day=MonthDay(month, row["day"]))
        saved = self.check_report(c.report())
        self.assertEqual(saved["origin"]["hexagram"], row["origin"])
        self.assertEqual(saved["variant"]["hexagram"], row["variant"])
        if "empty" in row:
            self.assertEqual("".join(saved["calendar"]["kongwang"]), row["empty"])
        if "spirits" in row:
            self.assertEqual([line["liushen"] for line in saved["lines"]], row["spirits"])
        self.assertEqual(saved["moving_positions"], sorted(map(int, row["changed"])))
        for index, expected in row["changed"].items():
            self.assertEqual(saved["lines"][int(index) - 1]["variant"]["zhi"], expected[-2])
        if row["id"] in ("zengshan-kun-dui-marriage", "yimao-qian-tai"):
            kind, expected = ("三刑", "寅巳申") if row["origin"] == "困" else ("三合", "午寅戌")
            groups = [g for g in saved["relations"]["groups"] if g["kind"] == kind]
            self.assertIn(expected, ["".join(p["branch"] for p in g["participants"]) for g in groups])

    def test_all_4096_casts_agree_with_reference_table(self):
        seen = set()
        for values in product(range(6, 10), repeat=6):
            c = DivinatorySymbol.from_line_values(values, month_day=RECORD)
            saved = json.loads(c.report().to_json())
            a, b, origin, variant = reference_cast(tuple(v - 6 for v in values))
            self.assertEqual(saved["origin"]["hexagram"], origin["name"])
            self.assertEqual(saved["variant"]["hexagram"], variant["name"])
            self.assertEqual(saved["origin"]["palace"], origin["palace"])
            self.assertEqual(saved["variant"]["relative_palace"], origin["palace"])
            self.assertEqual(saved["variant"]["palace"], variant["palace"])
            self.assertEqual(saved["line_values"], list(values))
            seen.add((a, b))
            self.assertEqual([r["position"] for r in saved["lines"]], list(range(1, 7)))
            self.assertEqual([r["value"] for r in saved["lines"]], list(values))
            self.assertEqual(
                [i + 1 for i, v in enumerate(values) if v in (6, 9)], [x["position"] for x in saved["changes"]]
            )
            self.assertEqual((saved["subject_position"], saved["object_position"]), (origin["shi"], origin["ying"]))
            for index, item in enumerate(saved["lines"]):
                base = item["origin"]
                self.assertEqual(base["ganzhi"] + base["wuxing"] + base["relative"], origin["origin"][index])
                target = variant["origin"][index]
                self.assertEqual(packed_line(item["variant"]), target[:3] + KINSHIPS[origin["palace"]][target[2]])
                self.assertIs(base["is_subject"], index + 1 == origin["shi"])
                self.assertIs(base["is_object"], index + 1 == origin["ying"])
                hidden = base["fushen"]
                self.assertEqual(packed_line(hidden) if hidden else None, origin["hidden"].get(str(index + 1)))
                self.assertEqual(item["is_changed"], a[index] != b[index])
                self.assertEqual(item["variant"]["source"], "化爻" if a[index] != b[index] else "之卦静爻同位")
            for change in saved["changes"]:
                index = change["position"] - 1
                self.assertEqual(change["origin_point"]["branch"], origin["origin"][index][1])
                self.assertEqual(change["transformed_point"]["branch"], variant["origin"][index][1])
        self.assertEqual(len(seen), len(HEXAGRAMS) ** 2)

    def test_casting_schema_respects_protocols(self):
        one = DivinatorySymbol.from_hexagram("遁", moving_lines=[1], month_day=RECORD)
        two = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=RECORD)
        numbers = DivinatorySymbol.from_numbers(10, 14, add_hour=True, now=AT)
        for chart, override in ((one, {"variant": "同人"}), (two, {"variant": None}), (numbers, {"moving_number": 4})):
            with self.subTest(override=override):
                data = self.check_report(chart.report())
                data["casting"].update(override)
                self.assertFalse(self.validator.is_valid(data))
                self.assertFalse(Draft202012Validator(chart.casting.json_schema()).is_valid(data["casting"]))

        with patch("divicast.sixline.casting.random.randrange", return_value=0):
            data = self.check_report(DivinatorySymbol.cast_random(now=AT).report())
        for field in ("values", "coin_side"):
            with self.subTest(missing=field):
                partial = deepcopy(data)
                del partial["casting"][field]
                self.assertFalse(self.validator.is_valid(partial))
        data["casting"]["unexpected"] = True
        self.assertFalse(self.validator.is_valid(data))

    def test_point_sources_depend_on_their_role(self):
        chart = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=RECORD)
        data = self.check_report(chart.report(yongshen=chart.changes[0].transformed))
        for path, replacement in [
            (("lines", 1, "origin", "fushen", "source"), "化爻"),
            (("changes", 0, "origin_point", "source"), "化爻"),
            (("changes", 0, "transformed_point", "source"), "本爻"),
            (("changes", 0, "transformed_point", "source"), "之卦静爻同位"),
            (("yongshen", "selected"), {"branch": "辰", "source": "月建", "position": None}),
            (("yongshen", "selected", "source"), "之卦静爻同位"),
            (("yongshen", "relations", "yongshen", "hits", 0, "source"), "之卦静爻同位"),
            (("relations", "pairs", 0, "first", "source"), "伏神"),
            (("relations", "pairs", 0, "second", "source"), "化爻"),
            (("relations", "groups", 0, "participants", 0, "source"), "之卦静爻同位"),
        ]:
            self.assert_rejected(data, path, replacement)
        star = next(i for i, s in enumerate(data["shensha"]) if s["hits"])
        self.assert_rejected(data, ("shensha", star, "hits", 0, "source"), "之卦静爻同位")

    def assert_rejected(self, data, path, bad):
        modified = deepcopy(data)
        current = modified
        for key in path[:-1]:
            current = current[key]
        with self.subTest(path=path, value=bad):
            current[path[-1]] = bad
            self.assertNotEqual(modified, data)
            self.assertFalse(self.validator.is_valid(modified))

    def test_schema_rejects_bad_structure(self):
        data = DivinatorySymbol.from_hexagrams("困", "兑", month_day=RECORD).report().to_dict()
        timed = DivinatorySymbol.from_meihua_time(AT).report().to_dict()
        meihua = timed.pop("meihua")
        self.assertFalse(self.validator.is_valid(timed))
        for path, bad in [
            (["meihua"], meihua),
            (["schema_version"], "2.0"),
            (["yaogua"], [1] * 6),
            (["line_values"], [6] * 5),
            (["lines"], []),
            (["lines", 0, "is_changed"], False),
            (["lines", 0, "position"], 0),
            (["lines", 0, "origin", "source"], "伏神"),
            (["calendar", "solar_terms"], "tyme_UTC+08:00"),
            (["lines", 1, "variant", "source"], "化爻"),
            (["lines", 0, "origin", "_point"], {}),
            (["calendar", "hour"], "甲子"),
            (["calendar", "day_boundary"], "23:00"),
            (["calendar", "day"], "甲丑"),
            (["casting", "input_format"], "unknown"),
            (["origin", "palace"], "无"),
            (["changes", 0, "transformed_point", "position"], None),
            (["yongshen"], None),
        ]:
            self.assert_rejected(data, path, bad)
