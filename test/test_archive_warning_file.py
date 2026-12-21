"""Written archives hold exactly one, current WARNING.md, whatever the source archive holds (#138)."""

import io
import pathlib
import warnings
import zipfile

import pytest

from solvis import FaultSystemSolution, InversionSolution
from solvis.solution.inversion_solution import BranchInversionSolution
from solvis.solution.inversion_solution.inversion_solution_file import WARNING

from .conftest import fslt

# this archive has two WARNING.md entries, both with outdated text
ARCHIVE = pathlib.Path(__file__).parent / "fixtures" / "PuysegurSmallSolution_compat.zip"


def _assert_one_current_warning(path: pathlib.Path | io.BytesIO):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        assert names.count("WARNING.md") == 1
        assert len(names) == len(set(names))
        assert archive.read("WARNING.md").decode() == WARNING


@pytest.mark.parametrize("compat", [True, False])
def test_inversion_solution_rewrites_have_one_warning_file(tmp_path, compat):
    first, second = tmp_path / "first.zip", tmp_path / "second.zip"

    with warnings.catch_warnings():
        warnings.filterwarnings("error", message="Duplicate name")
        InversionSolution.from_archive(ARCHIVE).to_archive(str(first), compat=compat)
        InversionSolution.from_archive(first).to_archive(str(second), compat=compat)

    _assert_one_current_warning(first)
    _assert_one_current_warning(second)


def test_fault_system_solution_rewrites_have_one_warning_file(tmp_path):
    solution = InversionSolution.from_archive(io.BytesIO(ARCHIVE.read_bytes()))
    fss = FaultSystemSolution.from_branch_solutions(
        BranchInversionSolution.new_branch_solution(solution, branch, fslt.short_name, "RUPTSET_ID")
        for branch in fslt.branches
    )
    first, second = tmp_path / "first.zip", tmp_path / "second.zip"

    with warnings.catch_warnings():
        warnings.filterwarnings("error", message="Duplicate name")
        fss.to_archive(str(first))
        FaultSystemSolution.from_archive(first).to_archive(str(second))

    _assert_one_current_warning(first)
    _assert_one_current_warning(second)


def test_filtered_fault_system_solution_has_one_warning_file():
    """`filter_solution` builds its own archive, which `CompositeSolution.to_archive` writes out as is."""
    solution = InversionSolution.from_archive(ARCHIVE)
    fss = FaultSystemSolution.from_branch_solutions(
        BranchInversionSolution.new_branch_solution(solution, branch, fslt.short_name, "RUPTSET_ID")
        for branch in fslt.branches
    )
    buffer = io.BytesIO(ARCHIVE.read_bytes())  # a source with duplicate, outdated entries
    fss.solution_file._archive = buffer
    ids = list(fss.solution_file.ruptures.head(20)["Rupture Index"])

    with warnings.catch_warnings():
        warnings.filterwarnings("error", message="Duplicate name")
        filtered = FaultSystemSolution.filter_solution(fss, ids)

    _assert_one_current_warning(filtered.solution_file._archive_buffer())
