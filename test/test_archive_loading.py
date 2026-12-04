"""Path-loaded solutions load their archive on demand, wherever it is used (#139)."""

import io
import zipfile

import pandas as pd
import pytest

from solvis import FaultSystemSolution
from solvis.solution import CompositeSolution

from .conftest import MINI_ARCHIVES, branch_solutions, fslt, slt


def _plain(df: pd.DataFrame) -> pd.DataFrame:
    """Drop the index and turn categorical columns into strings; the archive round trip doesn't keep categories."""
    df = df.reset_index(drop=True)
    for col in df.select_dtypes("category").columns:
        df[col] = df[col].astype(str)
    return df


@pytest.fixture(scope="module")
def fss_path(tmp_path_factory):
    fss = FaultSystemSolution.from_branch_solutions(branch_solutions(fslt, archive=MINI_ARCHIVES['PUY']))
    path = tmp_path_factory.mktemp("fss") / "fss.zip"
    fss.to_archive(str(path))
    return path


def test_composite_to_archive_with_path_loaded_fss(fss_path, tmp_path):
    fss = FaultSystemSolution.from_archive(fss_path)  # nothing read yet, so the archive isn't loaded
    composite = CompositeSolution(slt).add_fault_system_solution("PUY", fss)

    path = tmp_path / "composite.zip"
    composite.to_archive(path)

    # CompositeSolution.from_archive expects all of CRU, PUY and HIK, so read the PUY entry directly
    inner = zipfile.Path(path, at="PUY_fault_system_solution.zip").read_bytes()
    reloaded = FaultSystemSolution.from_archive(io.BytesIO(inner))
    pd.testing.assert_frame_equal(
        _plain(reloaded.solution_file.composite_rates),
        _plain(fss.solution_file.composite_rates),
        check_dtype=False,
    )


def test_filter_solution_with_path_loaded_fss(fss_path):
    # A smoke test, not a regression test: the old `assert solution_file._archive` could never fail here,
    # because filter_solution reads `fault_regime` (which loads the archive) before reaching it.
    # take the ids from a separate instance, so `fss` has read nothing before filter_solution
    # (from composite_rates, which holds only ruptures with a non-zero rate)
    rates = FaultSystemSolution.from_archive(fss_path).solution_file.composite_rates
    ids = sorted(rates["Rupture Index"].unique()[:3])
    fss = FaultSystemSolution.from_archive(fss_path)
    assert fss.solution_file._archive is None

    filtered = FaultSystemSolution.filter_solution(fss, ids)

    assert sorted(filtered.solution_file.ruptures["Rupture Index"]) == ids
    assert sorted(filtered.solution_file.composite_rates["Rupture Index"].unique()) == ids
