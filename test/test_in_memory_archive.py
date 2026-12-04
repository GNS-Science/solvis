"""Solutions derived from one loaded via `from_archive(BytesIO)` keep the in-memory source archive (#136)."""

import io
import pathlib

import pandas as pd
import pytest

from solvis import FaultSystemSolution, InversionSolution
from solvis.solution.inversion_solution import BranchInversionSolution

from .conftest import fslt

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
ARCHIVE = FIXTURES / "PuysegurSmallSolution_compat.zip"


def _plain(df: pd.DataFrame) -> pd.DataFrame:
    """Drop the index and turn categorical columns into strings; the archive round trip doesn't keep categories."""
    df = df.reset_index(drop=True)
    for col in df.select_dtypes("category").columns:
        df[col] = df[col].astype(str)
    return df


@pytest.fixture
def buffer_solution() -> InversionSolution:
    return InversionSolution.from_archive(io.BytesIO(ARCHIVE.read_bytes()))


def test_filter_solution_from_buffer_can_be_archived(buffer_solution, tmp_path):
    ids = buffer_solution.solution_file.ruptures.head(20)["Rupture Index"]
    new = InversionSolution.filter_solution(buffer_solution, ids)

    path = tmp_path / "filtered.zip"
    new.to_archive(str(path))
    reloaded = InversionSolution.from_archive(path)

    pd.testing.assert_frame_equal(
        reloaded.solution_file.rupture_rates.reset_index(drop=True),
        new.solution_file.rupture_rates.reset_index(drop=True),
        check_dtype=False,
    )
    assert list(reloaded.solution_file.ruptures["Rupture Index"]) == list(ids)


def test_new_branch_solution_from_buffer_can_be_archived(buffer_solution, tmp_path):
    branch = fslt.branches[0]
    bis = BranchInversionSolution.new_branch_solution(buffer_solution, branch, fslt.short_name, "RUPTSET_ID")

    path = tmp_path / "branch.zip"
    bis.to_archive(str(path))
    reloaded = InversionSolution.from_archive(path)

    pd.testing.assert_frame_equal(
        reloaded.solution_file.rupture_rates.reset_index(drop=True),
        buffer_solution.solution_file.rupture_rates.reset_index(drop=True),
        check_dtype=False,
    )


def test_fault_system_solution_from_buffer_branches_can_be_archived(tmp_path):
    def branch_solutions():
        for branch in fslt.branches:
            sol = InversionSolution.from_archive(io.BytesIO(ARCHIVE.read_bytes()))
            yield BranchInversionSolution.new_branch_solution(sol, branch, fslt.short_name, "RUPTSET_ID")

    fss = FaultSystemSolution.from_branch_solutions(branch_solutions())

    path = tmp_path / "fss.zip"
    fss.to_archive(str(path))
    reloaded = FaultSystemSolution.from_archive(path)

    pd.testing.assert_frame_equal(
        _plain(reloaded.solution_file.composite_rates), _plain(fss.solution_file.composite_rates), check_dtype=False
    )
    pd.testing.assert_frame_equal(
        _plain(reloaded.solution_file.aggregate_rates), _plain(fss.solution_file.aggregate_rates), check_dtype=False
    )
