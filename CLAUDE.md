# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Solvis is a Python library for analysis of OpenSHA Modular Fault System Solution files, used for New Zealand National Seismic Hazard Model (NSHM) research. License: AGPL-3.0-or-later.

## Development Commands

### Setup
```
pyenv local 3.12
uv sync --all-groups
```

### Testing
- `uv run pytest` — run all tests
- `uv run pytest test/<file>.py` — run a single test file
- `uv run pytest -k <keyword>` — filter tests by name
- `uv run tox` — full QA suite (tests across Python 3.12/3.13/3.14, lint, format)
- `uv run tox -e py312` — tests with coverage for a specific Python version

### Code Quality
- `uv run tox -e format` — apply formatting (ruff format + import sorting)
- `uv run tox -e lint` — lint and type checking (ruff + mypy)
- `uv run ruff format solvis test` — format code (line-length 120, quote style preserved)
- `uv run ruff check --fix solvis test` — lint, sort imports and apply safe fixes
- `uv run mypy solvis test` — type checking (uses pandera plugin)

### Documentation
- `mkdocs serve` — preview docs locally

## Architecture

### Core Classes (solvis/solution/)
- **InversionSolution** (`inversion_solution/`) — interface to a single OpenSHA inversion solution archive (zip file). Loads ruptures, fault sections, rates as DataFrames.
- **FaultSystemSolution** (`fault_system_solution/`) — aggregates multiple InversionSolutions sharing the same rupture set.
- **CompositeSolution** (`composite_solution.py`) — container for a complete NSHM model and its logic tree.

All three are exported from `solvis/__init__.py`.

### Filters (solvis/filter/)
Chainable, set-like filter classes for selecting ruptures:
- `RuptureIdFilter` — filter by rupture ID
- `ParentFaultIdFilter` — filter by parent fault
- `SubsectionIdFilter` — filter by subsection
- All inherit from `ChainableSetBase` and support set operations (union, intersection, difference).

### Key Modules
- `solvis/solution/dataframe_models.py` — Pandera DataFrameModel schemas for runtime DataFrame validation
- `solvis/solution/solution_participation.py` — rupture participation rate calculations
- `solvis/solution/solution_surfaces_builder.py` — geometry building for fault surfaces
- `solvis/solution/typing.py` — Protocol definitions for interfaces
- `solvis/geometry.py` — geometric calculations (Shapely-based; optional pyvista for 3D)
- `solvis/utils.py` — utilities including MFD histogram generation and GeoJSON export
- `solvis/scripts/cli.py` — Click-based CLI

### Dependencies
Core: geopandas, pandas, pandera, pyproj, nzshm-common, nzshm-model. Optional: pyvista (vtk extra), shapely (demo extra).

## Code Conventions

- **Line length:** 120 characters
- **Docstrings:** Google style
- **Formatting:** ruff format (quote style preserved) + ruff import sorting
- **Linting:** ruff (max-complexity 18) + mypy with pandera plugin
- **Test framework:** pytest with markers: `slow`, `performance`, `TODO_check_values`
- **Test fixtures:** test archives in `test/fixtures/`; fixtures defined in `test/conftest.py`
- **DataFrame validation:** Use Pandera DataFrameModel schemas for any new DataFrame structures
- **TYPE_CHECKING guards:** Used throughout for imports only needed by type checkers
