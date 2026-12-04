"""Solutions derived from one loaded via `from_archive(BytesIO)` keep the in-memory source archive (#136)."""

import io
import pathlib
import zipfile

import pandas as pd
import pytest

from solvis import FaultSystemSolution, InversionSolution
from solvis.solution.inversion_solution import BranchInversionSolution, InversionSolutionFile

from .conftest import fslt

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
ARCHIVE = FIXTURES / "PuysegurSmallSolution_compat.zip"


def _plain(df: pd.DataFrame) -> pd.DataFrame:
    """Drop the index and turn categorical columns into strings; the archive round trip doesn't keep categories."""
    df = df.reset_index(drop=True)
    for col in df.select_dtypes("category").columns:
        df[col] = df[col].astype(str)
    return df


def _copied_files(archive: zipfile.ZipFile) -> dict[str, bytes]:
    """The files `to_archive` copies from the source archive, by name.

    WARNING.md is left out: `to_archive` writes it again, so a solvis-written source ends up with two (see #4).
    """
    skip = set(InversionSolutionFile.DATAFRAMES) | {"WARNING.md"}
    return {name: archive.read(name) for name in archive.namelist() if name not in skip}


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
    assert _copied_files(reloaded.solution_file.archive) == _copied_files(zipfile.ZipFile(ARCHIVE))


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
    assert _copied_files(reloaded.solution_file.archive) == _copied_files(zipfile.ZipFile(ARCHIVE))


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


def test_derived_solution_has_its_own_archive_buffer(buffer_solution):
    """Derived solutions mustn't share the source's BytesIO: each ZipFile moves its read position."""
    ids = buffer_solution.solution_file.ruptures.head(20)["Rupture Index"]
    new = InversionSolution.filter_solution(buffer_solution, ids)

    assert new.solution_file._archive is not buffer_solution.solution_file._archive
    assert new.solution_file._archive.getvalue() == buffer_solution.solution_file._archive.getvalue()


def test_archive_reads_the_written_file_after_to_archive_path(buffer_solution, tmp_path):
    ids = buffer_solution.solution_file.ruptures.head(20)["Rupture Index"]
    new = InversionSolution.filter_solution(buffer_solution, ids)

    path = tmp_path / "filtered.zip"
    new.to_archive(str(path))

    rupts = InversionSolutionFile.RUPTS_PATH
    assert new.solution_file.archive.read(rupts) == zipfile.ZipFile(path).read(rupts)


def test_new_branch_solution_copies_average_slips(buffer_solution):
    bis = BranchInversionSolution.new_branch_solution(buffer_solution, fslt.branches[0], fslt.short_name, "RUPTSET_ID")
    source_slips = buffer_solution.solution_file.average_slips

    assert bis.solution_file.average_slips is not source_slips
    before = source_slips.iloc[0, -1]
    bis.solution_file.average_slips.iloc[0, -1] = before + 1
    assert source_slips.iloc[0, -1] == before
