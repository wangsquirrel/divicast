# Repository Guidelines

This file provides guidance to coding agent(like claude or codex) when working with code in this repository.

## Project Overview

Divicast is a Chinese metaphysics(玄学) library that provides programmatic chart generation for various traditional divination systems.. Currently supports:
- **六爻 (Six-line divination)**: Core divination system
- **八字 (Eight-character birth chart)**: Natal chart analysis including fortune cycles, patterns (格局)

Goal: Provide all mainstream Chinese divination systems as a library, published to PyPI.

## Chart design principles

- Prioritize accuracy and complete, system-specific data. Use consistent conventions for creating charts, selecting rules, querying typed results and exporting reports. Each system keeps its own inputs, defaults, terminology and algorithms.
- Use named factories and validate inputs and rules per chart. Record input provenance and effective rules. Preserve the outcome of any random step, such as the six line values in a random cast.
- Separate chart facts from optional heuristics. A heuristic must follow explicit, testable rules and be reproducible from the same inputs and method. Identify the method and document the basis for its results. Leave context-dependent interpretation and judgment to agents and skills.
- Build structured reports from the same results available to Python callers. Preserve full details and meaningful nulls. Omit unrequested sections. Consumers can select fields and control presentation.
- Follow the BaZi export-only contract for new reports, including the six-line redesign. Include `schema_version` and `library_version` so the schema and package can evolve independently. Callers save and inspect the exported JSON directly. Do not reconstruct report or chart objects or rerun calculations to view a saved result. Use chart factories for new calculations.
- Validate generated JSON against the serialization schema. Check saved values using ordinary JSON readers. Keep input validation and rule configuration separate from report export.

## Commands

```bash
# Install dependencies with uv
uv sync

# Run python with uv to ensure correct environment
uv run python ... # run python file or snippets. Never use plain python/python3 in this repository

# Run all tests
uv run python -m unittest

# CI checks library types, consumer examples and unit tests using the locked test group
uv sync --locked --group test
uv run --no-sync python -m mypy
uv run --no-sync python -m unittest

# Run a specific test file
uv run python -m unittest tests.test_geju

# Regenerate bundled schemas after changing report models
uv run python scripts/generate_schemas.py

# Optional: check reachable BaZi patterns and ordered preferences against the reviewed examples
uv run python -m tests.bazi_output_audit

# Run examples
uv run python examples/sixline_example.py
uv run python examples/sixline_chart_api.py
uv run python examples/bazi_example.py
uv run python examples/bazi_chart_api.py

# Build and publish to PyPI

uv sync --group test --locked # install the reviewed lockfile before release
uv run python -m unittest
uv build # build source distribution and wheel, outputs to dist/
# Push a reviewed version tag to publish with the GitHub Actions workflow below.

# GitHub Actions PyPI publishing
# .github/workflows/publish.yml publishes tagged releases like v0.2.4.
# Keep it aligned with CI: uv sync --group test, uv run python -m unittest,
# both examples, then uv build. PyPI should use Trusted Publishing for
# the pypi environment instead of storing an API token secret in GitHub.
```



## Code Architecture

### Source Structure

```
src/divicast/
├── base/
│   ├── symbol.py         # MetaphysicalSymbol enum base with integer codes and Chinese names
│   └── serialization.py  # Shared serialization helpers
├── local_time.py         # Civil, UTC+08 calendar and apparent solar clocks
├── rules.py              # Shared choices, with defaults defined by each system
├── entities/             # Core data models and logic for all divination systems
│   ├── ganzhi.py         # Heavenly Stems (天干), Earthly Branches (地支), Ten Gods (十神), Nayin (纳音), Twelve Zhangsheng
│   ├── pillars.py        # Shared immutable FourPillars of validated SixtyJiazi values
│   ├── protocols.py      # Structural HasWuxing, HasYinYang and HasGanzhi capabilities
│   ├── wuxing.py         # Five Elements (五行), YinYang
│   ├── trigram.py        # Eight Trigrams (八卦)
│   ├── daemon.py         # Gods/Deities (神煞)
│   ├── liushen.py        # Six Gods (六神)
│   └── relative.py       # Relative terms（六亲）
├── sixline/              # Six-line divination（六爻排盘）
│   ├── casting.py           # Casting protocols, validation and provenance
│   ├── divinatory_symbol.py  # DivinatorySymbol factories and queries
│   ├── calendar.py           # MonthDay and solar term boundaries
│   ├── details.py            # Frozen line and hexagram values
│   ├── relations.py          # Month, day, movement, hidden and branch relationships
│   ├── stars.py              # Shen Sha targets and actual hits
│   ├── rules.py              # SixLineRules
│   ├── report.py             # SixLineReport 1.0 and export sections
│   └── output.py             # Terminal rendering and legacy output
└── birth_chart/              # Eight-character birth chart (八字排盘)
    ├── birth.py              # BirthChart factories, queries & report assembly
    ├── luck.py               # Major cycles, yearly intervals and optional month segments
    ├── relations.py          # Dynamic relations, pillar matches and adjacent layer comparisons
    ├── output.py             # BirthChartReport 1.1 and optional sections
    ├── geju.py               # Fortune pattern (格局) calculation
    └── ...                   # Other files for 八字排盘
```

### Key Patterns

- **MetaphysicalSymbol**: Enum base in `base/symbol.py` with read-only codes and Chinese names; `next()` follows declaration order
- Use the named `DivinatorySymbol` factories in `docs/sixline_module.md`. `DivinatorySymbol.create()` is deprecated. Use `BirthChart.from_normalized_time()` or `BirthChart.from_local_time()` for birth charts. New paths select Tyme providers per chart.
- Entity symbol classes must keep a single canonical implementation. Do not keep duplicate `MetaphysicalSymbol` subclasses in multiple modules.
- Use typed relationship properties (`wuxing`, `yinyang`) and structural protocols instead of a generic `belongs_to` registry.
- Share `SixtyJiazi` and domain `FourPillars` between chart systems. Keep Pydantic output models separate from these domain values.
- Use frozen dataclasses for birth-chart results. Reuse full `PillarDetails` and `Relation.participants` throughout. The shared serialization base hides underscore-prefixed fields, including nested values and computed properties. Only opt in computed fields that belong in the output.
- For Python consumers, use `chart.natal`, `chart.luck` and `chart.at(target_dt)` from `divicast.birth_chart`. In `chart.report()`, load cycles, annual periods, target flows and scoring only when requested. Use actual transfer instants for active cycles.
- `flow.relations(through)` returns `FlowRelations`. Compare full adjacent layers before omitting purely natal events. Keep direct and background filters Python-only. Intersect each solar month with the actual yearly segments, preserving nonempty half-open intervals. Embedded current and next cycles omit their own relations.

- Six-line queries use `SixLineRules` and immutable results. `MonthDay` records have no timestamp or full pillars. Never invent historical values. Keep actual transformed lines separate from static positions in the full variant. Use the original palace for both sides' relatives. Hidden lines retain their source hexagram without its subject/object flags.
- Six-line casting conversion and validation belong to `sixline/casting.py`. CLI/MCP adapters consume the library's structured output directly and reuse its input and calendar models.
- Preserve `cnts`/`yaogua` as legacy 0–3 codes. New input uses `line_values` or `coin_counts` with an
  explicit `coin_side`. Do not describe legacy codes as traditional text-side counts or mutate caller input.
- `time_utils.create_four_pillars` uses validated per-call rules, defaults to 23:00 day rollover, and
  must not consult or change Tyme's global provider. Caller-supplied FourPillars must not be labeled time-derived.
  For the historical late-night jie exception, see `docs/known_issues.md`. Keep the six-line correction isolated from BaZi luck calculation.
- Maintain the source-based 64-hexagram fixtures and 4,096-cast regression in this library.

### Data Models

- `DivinatorySymbol.report()` builds `SixLineReport` from the chart's typed results. Preserve the full variant at all six positions. Only actual moving lines contribute to `changes`. Include `meihua` for lunar time casts and `yongshen` only on explicit selection. Keep `sixline/schema.json` in sync with `SixLineReport.json_schema()` and tests/test_sixline_report.py. Only `StandardDivinatorySymbolOutput` uses `sixline/legacy_schema.json` and the legacy JSON read tests.
- `BirthChartReport` includes schema_version, library_version, birth, rules and natal. Optional sections are luck, flow, period and heuristic_analysis. Keep `birth_chart/schema.json` in sync with `BirthChartReport.json_schema()` and tests/test_birth_report.py.
- Keep cached BaZi scoring maps read-only.
- Uses Pydantic for validation
- Use tyme4py's public APIs for calendar conversions, the current solar term, hour pillars and sexagenary years and months. Use its calendar days for date-only output and its solar times for chart instants. Independent ephemerides belong in test audits.

## Key Files

- `base/symbol.py`: all divination symbols are subclasses of MetaphysicalSymbol, which provides Chinese names, integer codes and cyclic traversal.
- `time_utils.py` handles calendar rules, four pillars, 旬空 and the shared `calendar_datetime()` conversion. Both systems use `JulianLeapTime` for Julian leap days that Python's `datetime` cannot represent.
- `birth_chart/birth.py`: birth chart（八字） assembly and analysis logic,
- `docs/bazi_module.md`: birth chart（八字） module design, capabilities, output structure, test coverage and edge cases.
- `docs/bazi_chart_api.md`: public Python chart API, supported methods, time boundaries, references and compatibility.
- `docs/bazi_output_coverage.md`: output sets and regression scope. Review differences before updating the analysis fixtures.
- `sixline/divinatory_symbol.py`: six-line（六爻） divination symbol generation and logic
- `docs/sixline_module.md`: six-line divination module design, capabilities, output structure, test coverage and edge cases.
- `docs/domain_values.md`: shared domain values, capability protocols and Python API migration.
- `docs/known_issues.md`: confirmed existing rule defects and deferred structural work; output-equivalence tests do not establish rule correctness.


## Coding Style & Naming Conventions
- Python 3.12+; follow standard PEP 8 with 4-space indentation.
- Use descriptive class names in `CapWords` and module/file names in `snake_case`.
- Tests follow `tests/test_*.py` naming; test classes are `Test*` and methods are `test_*`.

## Security & Configuration Tips
- Dependencies are defined in `pyproject.toml`; keep versions compatible with Python 3.12+.
- `tyme4py` is pinned because 八字 golden tests depend on exact calendar/solar-term boundary behavior; update fixtures and boundary tests deliberately when changing it.
- Runtime package version is read from package metadata in `src/divicast/__init__.py`; update `pyproject.toml` rather than hard-coding `__version__`.
- Avoid editing schema/data files unless updating corresponding tests.
