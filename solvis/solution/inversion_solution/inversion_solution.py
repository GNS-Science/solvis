r"""
This module handles the standard output of an OpenSHA grand inversion.

Classes:
    InversionSolution: A python interface for an OpenSHA Inversion Solution archive.
    BranchInversionSolution: A subclass of InversionSolution with some logic tree branch attributes.

Examples:
    ```py
    >>> solution = solvis.InversionSolution.from_archive(filename)
    >>> rupture_ids = solvis.filter\
            .FilterRuptureIds(solution)\
            .for_magnitude(min_mag=5.75, max_mag=6.25)
    >>>
    >>> rates = solution.section_participation_rates(rupture_ids)
    ```

    Rupture rates support arithmetic, returning new solutions:
    ```py
    >>> halved = solution * 0.5
    >>> mean = (solution1 + solution2) / 2  # same rupture ids and fault sections; keeps solution1's magnitudes
    >>>
    >>> # scale only ruptures below M8, using a pd.Series indexed by rupture id
    >>> mags = solution.solution_file.ruptures.set_index("Rupture Index")["Magnitude"]
    >>> factor = pd.Series(np.where(mags < 8, 0.5, 1.0), index=mags.index)
    >>> scaled = solution * factor
    ```
"""

import io
import logging
import numbers
import operator
import warnings
import zipfile
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd

from ..solution_surfaces_builder import SolutionSurfacesBuilder
from ..typing import ModelLogicTreeBranch
from .inversion_solution_file import InversionSolutionFile
from .inversion_solution_model import InversionSolutionModel

log = logging.getLogger(__name__)


# @inherit_docstrings
class InversionSolution:
    """A python interface for an OpenSHA Inversion Solution archive.

    Attributes:
     model: the dataframes model of the solution.
     solution_file: the archive file instance.
     fault_regime: the type of fault system.

    Methods:
     from_archive: deserialise an instance from zip archive.
     to_archive: serialise an instance to a zip archive.
     filter_solution: get a new InversionSolution instance, filtered by rupture ids.
     rupture_surface: get a geopandas dataframe representing a rutpure surface.
     fault_surfaces: get a geopandas dataframe representing the fault surfaces.

    Rate arithmetic:
     `+`, `-`, `*` and `/` apply to the rupture `Annual Rate` and return a new `InversionSolution`.
     The other operand may be a number, a `pd.Series` indexed by rupture id (its index must match the
     solution's rupture ids exactly), or another `InversionSolution` on the same rupture set
     (same rupture ids and fault sections; the result keeps the left operand's rupture properties).
     A number or series may also be the left operand of `+` and `*`. A `ValueError` is raised if the
     ruptures don't match or if the result has negative, infinite or NaN rates.
    """

    def __init__(self, solution_file: InversionSolutionFile | None = None):
        """Instantiate a new instance.

        Args:
            solution_file: A solution archive file instance.
        """
        self._solution_file = solution_file or InversionSolutionFile()
        self._model = InversionSolutionModel(self._solution_file)

    @property
    def model(self) -> InversionSolutionModel:
        """Get the pandas dataframes API model of the solution.

        Returns:
            An instance of type InversionSolutionModel containing fault sections, rupture rates,
            and other relevant data.
        """
        return self._model

    @property
    def solution_file(self) -> InversionSolutionFile:
        """Get the solution file instance for the solution.

        Returns:
            an instance of type InversionSolutionFile.
        """
        return self._solution_file

    @property
    def fault_regime(self) -> str:
        """Get the fault regime label."""
        return self._solution_file.fault_regime

    def to_archive(self, archive_path, base_archive_path=None, compat=False):
        """Write the current solution to a new zip archive.

        Optionally cloning data from a base archive.

        In non-compatible mode (the default) rupture ids may not be a contiguous, 0-based sequence,
        so the archive will not be suitable for use with opensha. Compatible mode will reindex rupture tables,
        so that the original rutpure ids are lost.

        Args:
            archive_path: path or buffrer to write.
            base_archive_path: path to an InversionSolution archive to clone data from.
            compat: if True reindex the dataframes so that the archive remains compatible with opensha.
        """
        return self._solution_file.to_archive(archive_path, base_archive_path, compat)

    def fault_surfaces(self) -> gpd.GeoDataFrame:
        """Get the geometry of the solution fault surfaces projected onto the earth surface.

        Returns:
            A geopandas dataframe with fault surface information.
        """
        return SolutionSurfacesBuilder(self).fault_surfaces()

    def rupture_surface(self, rupture_id: int) -> gpd.GeoDataFrame:
        """Get the geometry of the rupture surface projected onto the earth surface.

        Args:
            rupture_id: The ID of the rupture whose surface is desired.

        Returns:
            A geopandas dataframe with the rupture surface information.
        """
        return SolutionSurfacesBuilder(self).rupture_surface(rupture_id)

    @staticmethod
    def from_archive(instance_or_path: Path | str | io.BytesIO) -> 'InversionSolution':
        """Deserialise an inversion solution instance from a zip archive.

        Archive validity is checked with the presence of a `ruptures/indices.csv` file.

        Args:
            instance_or_path: a Path object, filename or in-memory binary IO stream

        Returns:
            An instance of `InversionSolution`.
        """
        new_solution_file = InversionSolutionFile()

        if isinstance(instance_or_path, io.BytesIO):
            with zipfile.ZipFile(instance_or_path, 'r') as zf:
                assert 'ruptures/indices.csv' in zf.namelist()
            new_solution_file._archive = instance_or_path
        else:
            assert Path(instance_or_path).exists()
            assert zipfile.Path(instance_or_path, at='ruptures/indices.csv').exists()
            new_solution_file._archive_path = Path(instance_or_path)
        return InversionSolution(new_solution_file)

    @staticmethod
    def filter_solution(solution: 'InversionSolution', rupture_ids: Iterable[int]) -> 'InversionSolution':
        """
        Filter the given solution by the specified rupture ids.

        This method doesn't modify any other parts of the solution (e.g trimming fault section tables or geojsons).

        Args:
            solution (InversionSolution): The input inversion solution to be filtered.
            rupture_ids (Iterable[int]): A collection of rupture ids to include in the filtered solution.

        Returns:
            InversionSolution: A new instance of InversionSolution containing only the ruptures with the given ids.
        """
        rr = solution.solution_file.ruptures
        ra = solution.solution_file.rupture_rates
        ri = solution.solution_file.indices
        avs = solution.solution_file.average_slips

        ruptures = rr[rr["Rupture Index"].isin(rupture_ids)].copy()
        rates = ra[ra["Rupture Index"].isin(rupture_ids)].copy()
        indices = ri[ri["Rupture Index"].isin(rupture_ids)].copy()
        average_slips = avs[avs["Rupture Index"].isin(rupture_ids)].copy()

        new_solution = InversionSolution()

        new_solution.solution_file.set_props(
            rates, ruptures, indices, solution.solution_file.fault_sections.copy(), average_slips
        )

        # TODO:  there should be a new in-memory archive ??
        new_solution.solution_file._archive_path = solution.solution_file.archive_path
        return new_solution

    # Make numpy defer to our operators instead of broadcasting over the solution as an object.
    __array_ufunc__ = None
    # Make pandas defer to our reflected operators (e.g. `series * solution`); DataFrame uses 4000.
    __pandas_priority__ = 5000
    # Subclasses whose rates are not a single `Annual Rate` column (e.g. FaultSystemSolution) set this False.
    _supports_rate_arithmetic = True

    def _rates_by_id(self) -> pd.Series:
        """Get the `Annual Rate` values indexed by `Rupture Index`, in the solution's row order."""
        rr = self.solution_file.rupture_rates
        return pd.Series(rr["Annual Rate"].to_numpy(dtype=float, na_value=np.nan), index=rr["Rupture Index"].to_numpy())

    def _with_rates(self, rates: pd.Series) -> 'InversionSolution':
        """Build a new solution, a copy of this one with `Annual Rate` replaced.

        Args:
            rates: new rate values indexed by `Rupture Index`.

        Returns:
            A new `InversionSolution` instance.

        Raises:
            ValueError: if any new rate is negative, infinite or NaN.
        """
        rr = self.solution_file.rupture_rates.copy()
        # Cast to the stored dtype (usually Float32) before validating, so values that overflow it are caught.
        with np.errstate(over='ignore'):
            new_rates = rr['Rupture Index'].map(rates).astype(rr['Annual Rate'].dtype)
        values = new_rates.to_numpy(dtype=float, na_value=np.nan)
        if not np.all(np.isfinite(values)):
            raise ValueError("Rate arithmetic produced infinite or NaN rupture rates.")
        if np.any(values < 0):
            raise ValueError("Rate arithmetic produced negative rupture rates.")
        rr['Annual Rate'] = new_rates

        new_solution = InversionSolution()
        new_solution.solution_file.set_props(
            rates=rr,
            ruptures=self.solution_file.ruptures.copy(),
            indices=self.solution_file.indices.copy(),
            fault_sections=self.solution_file.fault_sections.copy(),
            average_slips=self.solution_file.average_slips.copy(),
        )
        new_solution.solution_file._archive_path = self.solution_file.archive_path
        new_solution.solution_file._archive = self.solution_file._archive  # in-memory archives (from_archive(BytesIO))
        return new_solution

    def _aligned_series(self, other: pd.Series) -> pd.Series:
        """Align a rupture-indexed series to this solution's rupture order.

        Args:
            other: values indexed by `Rupture Index`.

        Returns:
            The series reindexed to match this solution's row order.

        Raises:
            ValueError: if the index has duplicates, or its rupture ids differ from this solution's.
        """
        ids = self._rates_by_id().index
        if not other.index.is_unique:
            raise ValueError("Series operand has duplicate rupture ids in its index.")
        if set(other.index) != set(ids):
            missing = len(set(ids) - set(other.index))
            extra = len(set(other.index) - set(ids))
            raise ValueError(
                f"Series operand index must match the solution's rupture ids exactly "
                f"({missing} missing, {extra} extra)."
            )
        return other.reindex(ids).astype(float)

    def _check_compatible(self, other: 'InversionSolution') -> None:
        """Check that another solution has the same ruptures as this one.

        Compares the rupture id sets, then the fault sections each rupture uses (the `indices` table),
        independent of row order and dtype. Rupture properties such as `Magnitude` are not compared, so
        solutions on the same rupture set with different magnitude scaling can be combined; the result keeps
        the left operand's rupture properties.

        Args:
            other: the other solution.

        Raises:
            ValueError: if the rupture ids or rupture fault section memberships differ.
        """
        ids = set(self._rates_by_id().index)
        other_ids = set(other._rates_by_id().index)
        if ids != other_ids:
            raise ValueError(
                f"Solutions have different rupture ids ({len(ids - other_ids)} only in left operand, "
                f"{len(other_ids - ids)} only in right operand)."
            )

        def section_membership(indices: pd.DataFrame) -> tuple[list[str], np.ndarray]:
            df = indices.set_index("Rupture Index").sort_index().dropna(axis="columns", how="all")
            return list(df.columns), df.to_numpy(dtype=float, na_value=np.nan)

        columns, values = section_membership(self.solution_file.indices)
        other_columns, other_values = section_membership(other.solution_file.indices)
        if columns != other_columns or not np.array_equal(values, other_values, equal_nan=True):
            raise ValueError("Solutions have the same rupture ids but different ruptures (fault sections differ).")

    def _rate_operation(self, other: object, op: Callable[[Any, Any], Any], reflected: bool = False) -> Any:
        """Apply an arithmetic operation to the rupture rates.

        Args:
            other: the other operand.
            op: a binary function from the `operator` module.
            reflected: if True, `other` is the left operand.

        Returns:
            A new `InversionSolution`, or `NotImplemented` for unsupported operand types.
        """
        for solution in (self, other):
            if isinstance(solution, InversionSolution) and not solution._supports_rate_arithmetic:
                raise TypeError(f"Rate arithmetic is not supported on {type(solution).__name__}")

        rates = self._rates_by_id()
        operand: Any
        if isinstance(other, numbers.Real) and not isinstance(other, bool):
            operand = float(other)
        elif isinstance(other, pd.Series):
            operand = self._aligned_series(other)
        elif isinstance(other, InversionSolution):
            self._check_compatible(other)
            operand = self._aligned_series(other._rates_by_id())
        else:
            return NotImplemented
        result = op(operand, rates) if reflected else op(rates, operand)
        return self._with_rates(result)

    def __add__(self, other: object) -> 'InversionSolution':
        return self._rate_operation(other, operator.add)

    def __radd__(self, other: object) -> 'InversionSolution':
        return self._rate_operation(other, operator.add, reflected=True)

    def __sub__(self, other: object) -> 'InversionSolution':
        return self._rate_operation(other, operator.sub)

    def __mul__(self, other: object) -> 'InversionSolution':
        return self._rate_operation(other, operator.mul)

    def __rmul__(self, other: object) -> 'InversionSolution':
        return self._rate_operation(other, operator.mul, reflected=True)

    def __truediv__(self, other: object) -> 'InversionSolution':
        return self._rate_operation(other, operator.truediv)

    @staticmethod
    def scale_rupture_rates(
        solution: 'InversionSolution',
        scale: float,
        rupture_ids: Iterable[int] | None = None,
    ) -> 'InversionSolution':
        """
        Scale the rupture rates by a given factor.

        Deprecated:
            Use rate arithmetic instead: `solution * scale`, or for a subset of ruptures,
            `solution * factor` where `factor` is a `pd.Series` indexed by rupture id.

        Args:
            solution (InversionSolution): The input inversion solution.
            scale (float): The scaling factor to apply to the rupture rates.
            rupture_ids (Optional[Iterable[int]], optional): Optional collection of specific rupture ids to scale.
                If provided, only these ruptures will be scaled; ids not in the solution are ignored.
                Defaults to None.

        Returns:
            InversionSolution: A new instance of InversionSolution with the scaled rupture rates.
        """
        warnings.warn(
            "scale_rupture_rates is deprecated; use solution * scale or solution * factor_series instead",
            DeprecationWarning,
            stacklevel=2,
        )
        if rupture_ids is None:
            return solution * scale

        ids = solution._rates_by_id().index
        factor = pd.Series(np.where(ids.isin(list(rupture_ids)), scale, 1.0), index=ids)
        return solution * factor


class BranchInversionSolution(InversionSolution):
    """Extend InversionSolution with the branch attributes.

    Attributes:
        branch: a logic tree branch instance.
        fault_system: A string representing the fault System (e.g `CRU`, 'HIK`).
        rupture_set_id: a string ID for the rupture_set_id.

    Methods:
        new_branch_solution: produce a new `BranchInversionSolution` instance.

    Todo:
        - can this functionality be done more simply and/or
        - can we make better use of latest `nzshm_model` and its' dataclasses.

    """

    branch: ModelLogicTreeBranch
    fault_system: str | None = ""
    rupture_set_id: str | None = ""

    @staticmethod
    def new_branch_solution(
        solution: InversionSolution, branch: ModelLogicTreeBranch, fault_system: str, rupture_set_id: str
    ) -> 'BranchInversionSolution':
        """Produce a new `BranchInversionSolution` instance with the given arguments.

        Args:
            solution: a solution instance.
            branch: a Logic tree branch instance (including branch metadata, weight, sources, etc).
            fault_system: a string representing the fault system (e.g `CRU`, 'HIK`).
            rupture_set_id: id for the rupture_set_id.
        """
        ruptures = solution.solution_file.ruptures.copy()
        rates = solution.solution_file.rupture_rates.copy()
        indices = solution.solution_file.indices.copy()

        # print(solution.solution_file.fault_sections)
        # assert 0

        bis = BranchInversionSolution()
        bis.branch = branch
        bis.fault_system = fault_system
        bis.rupture_set_id = rupture_set_id
        bis.solution_file.set_props(
            rates, ruptures, indices, solution.solution_file.fault_sections.copy(), solution.solution_file.average_slips
        )
        bis.solution_file._archive_path = solution.solution_file._archive_path
        return bis

    def __repr__(self):
        return f"{self.__class__}({self.fault_system})"
