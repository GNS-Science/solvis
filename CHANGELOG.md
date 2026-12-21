# Changelog

## [Unreleased]
### Fixed
- `InversionSolution.filter_solution`, `BranchInversionSolution.new_branch_solution` and `FaultSystemSolution.new_solution` (used by `from_branch_solutions`) keep the in-memory source archive, so solutions derived from `from_archive(BytesIO)` can be written with `to_archive` (#136)
- derived solutions get their own copy of the in-memory source buffer instead of sharing it, so reading them from different threads is safe (#136)
- after `to_archive(path)`, `solution_file.archive` reads the newly written file instead of the old source buffer (#136)
- `BranchInversionSolution.new_branch_solution` copies `average_slips`, so changing the branch's table no longer changes the source solution's (#136)
- `CompositeSolution.to_archive` no longer raises `RuntimeError: _archive is not defined` for a `FaultSystemSolution` loaded from a path and added with `add_fault_system_solution` (#139)
- `to_archive` and `FaultSystemSolution.filter_solution` write exactly one, current `WARNING.md`, instead of adding another copy (and a `Duplicate name` warning) each time a solvis-written archive is rewritten (#138)

### Changed
- `FaultSystemSolution.filter_solution` reads the source archive through the `archive` property instead of asserting that `_archive` is set. Not a user-facing fix: reading `fault_regime` earlier in the method always loaded the archive first (#139)

### Removed
- unused `WARNING` text in `fault_system_solution_file.py` (#138)
- tests: skipped timing-ratio tests `test_combo_filtering_options` and `test_subsection_filtering_options`; they timed helpers defined only in the test and measured pandas warm-up order, not the filter approach (#106)

## [1.5.0] 2026-12-04
### Added
- `InversionSolution` rate arithmetic: `+`, `-`, `*`, `/` with a number, a `pd.Series` indexed by rupture id, or another `InversionSolution` on the same rupture set (same rupture ids and fault sections; the result keeps the left operand's magnitudes); e.g. `(s1 + s2) / 2`, `sol * factor` (#86)

### Changed
- replaced black, isort and flake8 with ruff (#118)
- rate arithmetic results keep an in-memory source archive, so solutions loaded via `from_archive(BytesIO)` can be written with `to_archive` (#86)

### Deprecated
- `InversionSolution.scale_rupture_rates`: use `solution * scale` or `solution * factor_series`. It now raises `ValueError` for a negative `scale` and `TypeError` on a `FaultSystemSolution` (#86)

## [1.4.0] 2026-11-24
### Changed
- python: requires >=3.12,<4 (dropped 3.10, 3.11); test matrix 3.12, 3.13, 3.14
- deps: pandas 2→3 (pandas-stubs 3.1), nzshm-common 0.10→0.11, nzshm-model 0.15→0.16, pandera 0.35→0.36, mkdocstrings-python 1→2
- deps: minor/patch and transitive upgrades

### Fixed
- `rupture_sections` drops empty section slots explicitly (pandas 3 `stack()` keeps NA values)

### Removed
- deps: safety

## [1.3.5] 2026-11-12
### Changed
- deps: major (transitive): cryptography 48→50, filelock 3.25→3.32, pillow 13 (py>=3.11), pip 26.3, pymdown-extensions 10→12; minor/patch: all in-range upgrades via `uv lock --upgrade`

## [1.3.4] 2026-07-15
### Changed
- upgraded dependencies

## [1.3.3] 2026-04-30
### Changed
- upgraded dependencies
- Migrated build tooling from Poetry to uv

## [1.3.2] 2026-03-20

### Changed
 - Pandas 3 is explicitly not supported yet
 - upgraded a number of dependencies

## [1.3.1] 2026-01-20

### Changed
 - update dependencies for new advisories
 - updated `pyproject.toml` metadata for better PyPI handling.

## [1.3.0] 2025-12-04
### Changed
 - updated documentation on how to generate and plot MFD
 - changed name of solvis module to utils and hoisted to top level namespace

## [1.2.1] 2025-11-03
### Changed
 - added `audit` to tox config

### Removed
 - unused `mkdocs-with-pdf` dependency

## [1.2.0] 2025-09-14
### Changed
 - move pandera to main dependency group
 - new style pandera import statement

### Removed
 - failing performance test

## [1.1.1] 2025-10-09
### Changed
 - CI/CD workflows updated.
 - migrated `pyproject.toml` to [PEP 508](https://peps.python.org/pep-0508) as per poetry v2.2 docs.

## [1.1.0] 2025-10-06
### Changed
 - updates python packages with security warnings.

### Added
 - pip-audit and safety to dev tools for security audits.

### Removed
 - drop support for python 3.9 to resolve typing issues with pandas. 

## [1.0.0] 2025-02-28
 - version update for v1.0.0 release
 - updated `nzshm-model` dependency to use pypi

## [1.0.0-beta-0] 2025-02-27
## Changed
 - 'refactored the usage docs

## Added
 - `join_type` argument as needed in `FilterRutpureId` methods.

# Removed
 - methods are no longer exported from the top-level package.

## [1.0.0-alpha] 2025-02-20

## Changed
 - drop_zero_rate differentiates between FSS and IS;
 - faster testing (~3 times faster)
 - documentation improvements
 - fix many deprecation warnings
 - updated dependencies: geopandas, pandas, numpy, pyvista libs
 - read_csv dtype configuration improvements
 - many old functions are deprecated/migrated to new filter package
 - refactor dataframe dtypes
 - standardise participation functions API and return columns
 - refactor `solvis.inversion_solution` package to `solvis.solution` and collect modules into packages
 - new packages `solvis.solution.inversion_solution` and  `solvis.solution.fault_system_solution`
 - improved test coverage
 - refactored to/from archive code to reinstate some skipped tests
 - doc/typing improvements
 - fixes to the dynamic docstrings helper class & setup
 - API simplifications
 - updated flake8 and applied many docstring fixes.
 - refactored participation methods into module/class.
 - use valid NSHM fault names in docstring examples.
 - `FilterParentFaultIds` class is now chainable, like the other filters.
 - fix for #77 (drop_zero_rates is ignored)

## Added
 - new filter package providing classes for filtering solutions
 - support for 3d geometry (thanks @voj)
 - simplify FSS participation using rate_weighted_mean
 - participation performance testing;
 - added participation methods to fault_system_solution
 - a simple rupture grouping algorithm (can this be a different type of filter??);
 - `pandera` library for dataframe model validations and better docs
 - ChainableSet now supports set.symmetric_difference
 - named_fault support in filtering and solution participation.
 - new scale_rupture_rates() method on InversionSolution

## Removed
 - deprecated `solvis.solvis` functions removed.
 - deprecated `solvis.inversion_solution.*` functions/methods removed.

## [0.12.3] 2024-07-04
bump version to verify new pypi workflow

## [0.12.2] 2024-07-04

## [0.12.1] 2024-07-04

## Changed
 - nzshm-model to 0.10.6
 - fixes for above
 - removed twine from tox config

## [0.12.0-alpha.2] - 2024-07-03
## Changed
 - nzshm-common now ^0.8.1
 - use python3.9 compatible typing syntax (`Union` vs `|`)

## [0.12.0-alpha.1] - 2024-06-19
## Added
- `SetOperationEnum` for set joining operations
- `InversionSolutionOperations.get_rupture_ids_for_fault_names`
- `InversionSolutionOperations.get_rupture_ids_for_location_radius`
## Changed
- Updated dependencies:
    - nzhsm-common to ^0.7
    - nzshm-model to ^0.6 (will need further refactoring for higher versions)
- `circle_polygon` radius typed for float, so it can work work floats or ints
## Deprecated
- `get_ruptures_intersecting` renamed to `get_rupture_ids_intersecting`
- `get_ruptures_for_parent_fault` renamed to `get_rupture_ids_for_parent_fault`


## [0.12.0-alpha] - 2024-06-14
## Added
- Support for Python 3.10, 3.11
- MkDocs 1.6 and documentation configuration
- Docstrings, examples and type hinting for a variety of functions
- CONTRIBUTING.md
- Documentation stubs for installation, testing, usage, scripts.
- `solvis.geometry.resolve_azimuth` function for `refine_dip_direction` edge cases
## Removed
- Support for Python 3.8, soon to be EOL

## [0.11.1] - 2024-03-04
## Fixed
- mfd_hist function updated for pandas v2 compatibility

## [0.11.0] - 2023-12-13
## Changed
- remove unnecessary poetry groups from pyproject.toml
- fix missing indices error
- *.to_archive() base_archive_path can None if we already have a valid self._archive
- internal changes to _archive representation (now BytesIO)
- remove unneeded opensha artefacts from FaultSystemSolution

## Added
- FaultSystemSolution.to_archive() adds a solution/rates.csv file, with Annual rates from rate_weighted_mean aggregate.

## [0.10.0] - 2023-11-28
## Changed
- change class property names to clarify if rates are rupture rates or slip rates
- remove units from DataFrame column names

## [0.9.0] - 2023-11-24
## Added
- solution slip rate property and method (fault_sections_with_solution_slip_rates, get_solution_slip_rates_for_parent_fault)

## [0.8.1] - 2023-07-18
## Changed
- patch version bump for GHA changes

## [0.8.0] - 2023-06-28
## Added
- new solivs method parent_fault_names
- utility script for MFD calculaton checks

## [0.7.0] - 2023-04-26
## Changed
- fault_system_solution now uses fast_indices.csv instead of indices.csv
- remove dtype arg to from_csv to improve load performance

## Changed
- updated nzshm_model
- added perf test to CLI

## [0.6.0] - 2023-04
## Added
- FaultSystemSolution.filter_solution method
## Changed
- removed solvis helps new_sol and filter_solution, these must be used as the respective class methods

## [0.5.0] - 2023-03
## Added
- CompositeSolution with aggregate rates;
- to_archive() with compatible mode
- solution.filter_solution is preferred; .new_sol is deprecated;
## Changed
- InversionSolution is now composed from three modules.
- typing improvements

## [0.4.0] - 2023-02-21
## Added
- geometric surface projections from fault sections
- 3D distance calculation for both crustal and subduction subduction faults systems
- new_solution helper function in InversionSolution class (used by solvis.new_sol)
- add some performance tests using `pytest.mark.performance`
- helper functions for dip-direction, bearing etc in geometry package

## Changed
- `pytest.mark.slow` for some potentially slow tests
- surfaces now use LineString (not Polygon) for Faults with dip-deg=90. eg Fowlers
- module package refactoring

## [0.3.1] - 2022-12-22
## Changed
- refactored project structure for packaging
- changelog format for bump2version

## Added
- poetry with: pytest, coverage, tox, flake8, mypy, black, isort, bump2version

## [0.3.0] - 2022-04-05
## Changed
- improvements to mfd_hist
