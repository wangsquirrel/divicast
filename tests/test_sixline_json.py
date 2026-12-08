"""The Pydantic reader and the published JSON Schema share the same chart fixtures."""

import json
import unittest
from datetime import datetime
from importlib.resources import files
from itertools import product
from unittest.mock import patch

from jsonschema import Draft7Validator, Draft202012Validator
from jsonschema.validators import validator_for
from pydantic import ValidationError

from divicast.sixline import CastingInput, DivinatorySymbol, StandardDivinatorySymbolOutput, to_standard_format
from divicast.time_utils import create_four_pillars
from tests.sixline_cases import COIN_TIME_CASES, MEIHUA_CASES, MEIHUA_YEAR_TURN, legacy_fields


class TestSixlineJson(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema_file = files("divicast.sixline").joinpath("schema.json")
        cls.bundled = json.loads(schema_file.read_text(encoding="utf-8"))
        cls.validators = []
        for schema in (cls.bundled, StandardDivinatorySymbolOutput.model_json_schema(mode="serialization")):
            validator = validator_for(schema, default=Draft7Validator)
            validator.check_schema(schema)
            cls.validators.append(validator(schema))
        cls.year_turn = [
            to_standard_format(DivinatorySymbol.from_meihua_time(datetime.fromisoformat(when)))
            for when in MEIHUA_YEAR_TURN
        ]

    def assert_accepts(self, payload):
        record = json.loads(payload)
        for validator in self.validators:
            validator.validate(record)
        return StandardDivinatorySymbolOutput.model_validate_json(payload)

    def assert_rejects(self, record):
        for validator in self.validators:
            self.assertFalse(validator.is_valid(record))
        with self.assertRaises(ValidationError):
            StandardDivinatorySymbolOutput.model_validate_json(json.dumps(record))

    def test_bundled_schema_declares_its_dialect_and_matches_model(self):
        self.assertEqual(self.bundled, StandardDivinatorySymbolOutput.model_json_schema())
        for validator in self.validators:
            self.assertIs(type(validator), Draft202012Validator)

    def test_round_trip_each_casting_protocol(self):
        case = COIN_TIME_CASES[0]
        back = case["back_counts"]
        now = datetime.fromisoformat(case["now"])
        with self.assertWarns(DeprecationWarning):
            legacy = DivinatorySymbol.create(now=now, cnts=back)
        with patch("divicast.sixline.casting.random.randrange", side_effect=range(6)):
            random = DivinatorySymbol.cast_random(now=now)
        charts = [
            legacy, random,
            DivinatorySymbol.from_line_values(case["expected"]["line_values"], now=now),
            DivinatorySymbol.from_coin_counts(back, coin_side="back", now=now),
            DivinatorySymbol.from_coin_counts([3 - count for count in back], coin_side="text", now=now),
        ]
        default_clock = to_standard_format(DivinatorySymbol.from_line_values(case["expected"]["line_values"]))
        self.assertEqual(default_clock.calendar.time_basis, "system_clock_utc8")
        for chart in [*map(to_standard_format, charts), *self.year_turn, default_clock]:
            self.validators[0].validate(chart.model_dump())
            for exclude_none in (False, True):
                with self.subTest(source=chart.casting, time=chart.time, exclude_none=exclude_none):
                    self.assertEqual(self.assert_accepts(chart.model_dump_json(exclude_none=exclude_none)), chart)

    def test_round_trip_provided_pillars(self):
        late_zi = datetime(2026, 9, 16, 23)
        pillars = create_four_pillars(late_zi, calc_rules={"zi_hour": "lunar_sect2_day_same"})
        for now in (late_zi, None):
            chart = to_standard_format(DivinatorySymbol.from_line_values([7] * 6, now=now, bazi=pillars))
            for exclude_none in (False, True):
                with self.subTest(now=now, exclude_none=exclude_none):
                    payload = chart.model_dump_json(exclude_none=exclude_none)
                    self.assertEqual(self.assert_accepts(payload), chart)

    def test_missing_calendar_defaults_after_compact_dump(self):
        now = datetime(2026, 9, 16, 23)
        for kwargs in ({}, {"calc_rules": {"zi_hour": "lunar_sect2_day_same"}}, {"bazi": create_four_pillars(now)}):
            chart = to_standard_format(DivinatorySymbol.from_line_values([7] * 6, now=now, **kwargs))
            with self.subTest(kwargs=kwargs):
                compact = chart.model_dump_json(exclude_none=True, exclude_defaults=True)
                self.assertEqual(self.assert_accepts(compact).calendar, chart.calendar)

    def test_compact_provided_calendar_keeps_explicit_rules(self):
        wire = self.year_turn[0].model_dump(mode="json", exclude_none=True)
        known = {
            "solar_terms": "tyme_UTC+08:00", "year_boundary": "lichun", "month_boundary": "jie",
            "day_boundary": "23:00", "zi_hour": "default_next_day",
        }
        for rules in ({"day_boundary": "23:00"}, known):
            external = {"pillar_source": "provided", **rules}
            chart = self.assert_accepts(json.dumps(wire | {"calendar": external}))
            for exclude_none in (True, False):
                with self.subTest(rules=rules, exclude_none=exclude_none):
                    payload = chart.model_dump_json(exclude_defaults=True, exclude_none=exclude_none)
                    self.assertEqual(self.assert_accepts(payload).calendar, chart.calendar)
                    if exclude_none:
                        self.assertEqual(json.loads(payload)["calendar"], external)
        selected = chart.model_dump(exclude_defaults=True, include={"calendar": {"day_boundary"}})
        self.assertEqual(selected, {"calendar": {"day_boundary": "23:00"}})
        filtered = chart.model_dump(exclude_defaults=True, exclude={"calendar": {"zi_hour"}})
        self.assertNotIn("zi_hour", filtered["calendar"])

    def test_invalid_manual_and_random_records(self):
        chart = to_standard_format(DivinatorySymbol.from_line_values([7] * 6, now=datetime(2024, 1, 1)))
        wire = chart.model_dump(mode="json", exclude_none=True)
        coins = {"input_format": "coin_counts", "coin_side": "back"}
        invalid = (
            coins, coins | {"values": None}, coins | {"values": [1] * 5}, coins | {"values": [1] * 7},
            {"input_format": "coin_counts", "values": [1] * 6},
            coins | {"values": [1] * 6, "coin_side": None}, coins | {"values": [1] * 6, "coin_side": "heads"},
            *(coins | {"values": [value] * 6} for value in (-1, 4, True, "1", 1.5)),
            {"input_format": "legacy_yaogua", "values": [9] * 6},
            {"input_format": "line_values"}, {"input_format": "line_values", "values": [3] * 6},
            {"input_format": "line_values", "values": [7] * 6, "coin_side": "text"},
            {"input_format": "random_three_coins", "values": [1] * 6},
            {"input_format": "random_three_coins", "coin_side": "back"},
        )
        for record in invalid:
            with self.subTest(record=record):
                self.assert_rejects(wire | {"casting": record})

    def test_manual_records_match_the_chart(self):
        lines = [6, 7, 8, 9, 7, 8]
        chart = DivinatorySymbol.from_line_values(lines, now=datetime(2024, 1, 1))
        wire = to_standard_format(chart).model_dump(mode="json", exclude_none=True)
        codes = wire["yaogua"]
        records = (
            {"input_format": "line_values", "values": lines},
            {"input_format": "legacy_yaogua", "values": codes},
            {"input_format": "coin_counts", "coin_side": "back", "values": codes},
            {"input_format": "coin_counts", "coin_side": "text", "values": [3 - code for code in codes]},
        )
        for record in records:
            with self.subTest(record=record, representation="JSON number"):
                numeric = record | {"values": [float(value) for value in record["values"]]}
                restored = self.assert_accepts(json.dumps(wire | {"casting": numeric}))
                self.assertEqual(json.loads(restored.model_dump_json(exclude_none=True))["casting"], record)
                self.assertTrue(all(type(value) is int for value in restored.casting.values))
                with self.assertRaises(ValidationError):
                    CastingInput.model_validate(numeric)

            with self.subTest(record=record, representation="omitted line_values"):
                compact = {key: value for key, value in wire.items() if key != "line_values"} | {"casting": record}
                self.assertIsNone(self.assert_accepts(json.dumps(compact)).line_values)
                for index in range(6):
                    changed = codes.copy()
                    changed[index] = (changed[index] + 1) % 4
                    with self.subTest(position=index + 1):
                        self.assert_rejects(compact | {"yaogua": changed})
        self.assert_rejects(wire | {"casting": records[-1] | {"coin_side": "back"}})

    def test_top_level_values_match_yaogua_without_a_manual_record(self):
        wire = legacy_fields(self.year_turn[0].model_dump(mode="json", exclude_none=True))
        lines = [code + 6 for code in wire["yaogua"]]
        for provenance in ({}, {"casting": None}, {"casting": {"input_format": "random_three_coins"}}):
            with self.subTest(provenance=provenance):
                payload = wire | provenance
                self.assertIsNone(self.assert_accepts(json.dumps(payload)).line_values)
                self.assertEqual(self.assert_accepts(json.dumps(payload | {"line_values": lines})).line_values, lines)
                changed = lines.copy()
                changed[-1] = 6 + (lines[-1] - 6 + 1) % 4
                self.assert_rejects(payload | {"line_values": changed})

    def test_legacy_records_and_optional_fields(self):
        wire = self.year_turn[0].model_dump(mode="json", exclude_none=True)
        old_calendar = wire["calendar"].copy()
        del old_calendar["time_basis"]
        self.assertEqual(self.assert_accepts(json.dumps(wire | {"calendar": old_calendar})), self.year_turn[0])
        legacy = legacy_fields(wire)
        for record in (legacy, legacy | dict.fromkeys(("line_values", "casting", "calendar"))):
            result = self.assert_accepts(json.dumps(record))
            self.assertEqual(result.model_dump(mode="json", exclude_none=True), legacy)
        provided = {"pillar_source": "provided", "day_boundary": "00:00"}
        restored = self.assert_accepts(json.dumps(legacy | {"calendar": provided}))
        self.assertEqual(restored.model_dump(exclude_none=True)["calendar"],
                         {"time_basis": "caller_normalized_naive", **provided})
        without_lines = {k: v for k, v in wire.items() if k != "line_values"}
        for record in (without_lines, without_lines | {"line_values": None}):
            self.assertIsNone(self.assert_accepts(json.dumps(record)).line_values)
            self.assert_rejects(record | {"yaogua": self.year_turn[1].yaogua})
        for invalid in ([1] * 5, [1] * 7, [True] * 6, [4] * 6):
            with self.subTest(invalid=invalid):
                self.assert_rejects(legacy | {"yaogua": invalid})

    def test_json_numbers_with_integer_values(self):
        chart = self.year_turn[1]
        wire = chart.model_dump(mode="json", exclude_none=True)
        lines = [float(value) for value in wire["line_values"]]
        wire.update(yaogua=[float(code) for code in wire["yaogua"]], line_values=lines)
        wire["casting"]["values"] = lines
        self.assertEqual(self.assert_accepts(json.dumps(wire)), chart)
        with self.assertRaises(ValidationError):
            StandardDivinatorySymbolOutput.model_validate(legacy_fields(wire))
        with self.assertRaises(ValidationError):
            CastingInput.model_validate(wire["casting"])

    def test_meihua_rejects_conflicting_line_encodings(self):
        before, after = [chart.model_dump(mode="json", exclude_none=True) for chart in self.year_turn]
        self.assert_rejects(before | {"casting": after["casting"]})
        for key, minimum in (("yaogua", 0), ("line_values", 6)):
            for index in range(6):
                with self.subTest(field=key, position=index + 1):
                    values = before[key].copy()
                    values[index] = minimum + (values[index] - minimum + 1) % 4
                    self.assert_rejects(before | {key: values})

    def test_meihua_rejects_invalid_casting_records(self):
        wire = self.year_turn[0].model_dump(mode="json", exclude_none=True)
        lines = wire["line_values"]
        invalid = (
            {}, {"values": None}, {"values": lines[:-1]}, {"values": lines + [7]},
            *({"values": [value, *lines[1:]]} for value in (0, 10, 6.5, "6", True)),
            {"values": lines, "coin_side": "text"}, {"values": lines, "coin_side": "back"},
        )
        for fields in invalid:
            with self.subTest(fields=fields):
                self.assert_rejects(wire | {"casting": {"input_format": "meihua_time", **fields}})
        for values in ([7] * 6, [9, 7, 9, 7, 7, 7], [7, 9, 7, 7, 7, 7]):
            with self.subTest(values=values):
                self.assert_rejects(wire | {
                    "yaogua": [v - 6 for v in values], "line_values": values,
                    "casting": {"input_format": "meihua_time", "values": values},
                })

    def test_meihua_metadata_accepts_exactly_the_witnessed_casts(self):
        expected = {tuple(map(int, case["line_values"])) for case in MEIHUA_CASES if case["case"] == "full"}
        schema = self.validators[0].evolve(schema=self.bundled["$defs"]["CastingInput"])
        by_schema, by_model = set(), set()
        for values in product(range(6, 10), repeat=6):
            casting = {"input_format": "meihua_time", "values": list(values)}
            if schema.is_valid(casting):
                by_schema.add(values)
            try:
                CastingInput.model_validate_json(json.dumps(casting))
            except ValidationError:
                continue
            by_model.add(values)
        self.assertEqual(by_schema, expected)
        self.assertEqual(by_model, expected)
