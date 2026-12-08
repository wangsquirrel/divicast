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
        inputs = (
            {"cnts": back},
            {"line_values": case["expected"]["line_values"]},
            {"coin_counts": back, "coin_side": "back"},
            {"coin_counts": [3 - count for count in back], "coin_side": "text"},
            {},
        )
        with patch("divicast.sixline.casting.random.randrange", side_effect=range(6)):
            charts = [
                to_standard_format(DivinatorySymbol.create(now=datetime.fromisoformat(case["now"]), **kwargs))
                for kwargs in inputs
            ]
        default_clock = to_standard_format(DivinatorySymbol.create(line_values=case["expected"]["line_values"]))
        self.assertEqual(default_clock.calendar.time_basis, "system_clock_utc8")
        for chart in [*charts, *self.year_turn, default_clock]:
            self.validators[0].validate(chart.model_dump())
            for exclude_none in (False, True):
                with self.subTest(source=chart.casting, time=chart.time, exclude_none=exclude_none):
                    self.assertEqual(self.assert_accepts(chart.model_dump_json(exclude_none=exclude_none)), chart)

    def test_round_trip_provided_pillars(self):
        late_zi = datetime(2026, 9, 16, 23)
        pillars = create_four_pillars(late_zi, calc_rules={"zi_hour": "lunar_sect2_day_same"})
        for now in (late_zi, None):
            chart = to_standard_format(DivinatorySymbol.create(now=now, bazi=pillars, line_values=[7] * 6))
            for exclude_none in (False, True):
                with self.subTest(now=now, exclude_none=exclude_none):
                    payload = chart.model_dump_json(exclude_none=exclude_none)
                    self.assertEqual(self.assert_accepts(payload), chart)

    def test_legacy_records_and_optional_fields(self):
        wire = self.year_turn[0].model_dump(mode="json", exclude_none=True)
        old_calendar = wire["calendar"].copy()
        del old_calendar["time_basis"]
        self.assertEqual(self.assert_accepts(json.dumps(wire | {"calendar": old_calendar})), self.year_turn[0])
        del old_calendar["solar_terms"]
        for calendar in (old_calendar, old_calendar | {"solar_terms": "tyme_UTC+08:00"}):
            restored = self.assert_accepts(json.dumps(wire | {"calendar": calendar}))
            self.assertEqual(restored.calendar.solar_terms, "tyme_UTC+08:00")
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
