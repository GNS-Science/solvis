"""Tests for rate arithmetic on InversionSolution (issue #86)."""

import io
import operator
import pathlib

import numpy as np
import pandas as pd
import pytest

from solvis import InversionSolution
from solvis.solution.inversion_solution import BranchInversionSolution


def rates_by_id(sol: InversionSolution) -> pd.Series:
    rr = sol.solution_file.rupture_rates
    return rr.set_index("Rupture Index")["Annual Rate"].astype(float)


# ---------------------------------------------------------------------------
# Task 1: scalar operands
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "op, scalar",
    [
        (operator.add, 0.001),
        (operator.sub, 0.0),
        (operator.mul, 2),
        (operator.mul, np.float64(0.5)),
        (operator.truediv, 4.0),
    ],
)
def test_scalar_ops(puysegur_small_fixture, op, scalar):
    sol = puysegur_small_fixture
    before = sol.solution_file.rupture_rates.copy()
    new = op(sol, scalar)

    assert type(new) is InversionSolution
    assert new is not sol
    expected = op(before["Annual Rate"].astype(float), float(scalar))
    np.testing.assert_allclose(new.solution_file.rupture_rates["Annual Rate"].astype(float), expected, rtol=1e-6)
    assert new.solution_file.rupture_rates["Annual Rate"].dtype == before["Annual Rate"].dtype
    pd.testing.assert_frame_equal(sol.solution_file.rupture_rates, before)  # operand untouched
    assert new.solution_file.archive_path == sol.solution_file.archive_path


def test_reflected_scalar_ops(puysegur_small_fixture):
    sol = puysegur_small_fixture
    pd.testing.assert_series_equal(rates_by_id(2 * sol), rates_by_id(sol * 2))
    pd.testing.assert_series_equal(rates_by_id(0.001 + sol), rates_by_id(sol + 0.001))
    pd.testing.assert_series_equal(rates_by_id(np.float64(2) * sol), rates_by_id(sol * 2))


@pytest.mark.parametrize("expr", [lambda s: 1 - s, lambda s: 1 / s])
def test_unsupported_reflected_ops_raise_type_error(puysegur_small_fixture, expr):
    with pytest.raises(TypeError):
        expr(puysegur_small_fixture)


@pytest.mark.parametrize("other", [np.array([1.0]), [1.0], "x", True])
def test_unsupported_operand_types_raise_type_error(puysegur_small_fixture, other):
    with pytest.raises(TypeError):
        puysegur_small_fixture * other


def test_negative_result_raises(puysegur_small_fixture):
    with pytest.raises(ValueError, match="negative"):
        puysegur_small_fixture - 1.0


def test_divide_by_zero_raises(puysegur_small_fixture):
    with pytest.raises(ValueError):
        puysegur_small_fixture / 0


def test_float32_overflow_raises(puysegur_small_fixture):
    # 1e42 * rate is finite in float64 but overflows the archive's Float32 `Annual Rate` column.
    assert puysegur_small_fixture.solution_file.rupture_rates["Annual Rate"].dtype == "Float32"
    with pytest.raises(ValueError, match="infinite"):
        puysegur_small_fixture * 1e42


def with_missing_rate(sol: InversionSolution) -> InversionSolution:
    rr = sol.solution_file.rupture_rates.copy()
    rr.loc[rr.index[0], "Annual Rate"] = pd.NA
    new = InversionSolution()
    new.solution_file.set_props(
        rates=rr,
        ruptures=sol.solution_file.ruptures.copy(),
        indices=sol.solution_file.indices.copy(),
        fault_sections=sol.solution_file.fault_sections.copy(),
        average_slips=sol.solution_file.average_slips.copy(),
    )
    return new


def test_missing_rate_raises_clear_error(puysegur_small_fixture):
    with pytest.raises(ValueError, match="NaN"):
        with_missing_rate(puysegur_small_fixture) * 0.5
    with pytest.raises(ValueError, match="NaN"):
        puysegur_small_fixture + with_missing_rate(puysegur_small_fixture)


def test_result_round_trips_to_archive(puysegur_small_fixture, tmp_path):
    sol = puysegur_small_fixture
    new = sol * 0.5
    path = tmp_path / "scaled.zip"
    new.to_archive(str(path), base_archive_path=sol.solution_file.archive_path)
    reloaded = InversionSolution.from_archive(path)
    np.testing.assert_allclose(rates_by_id(reloaded), rates_by_id(sol) * 0.5, rtol=1e-6)


# ---------------------------------------------------------------------------
# Task 2: pd.Series operands indexed by rupture id
# ---------------------------------------------------------------------------


def magnitude_factor(sol: InversionSolution, below: float = 8.0, scale: float = 0.5) -> pd.Series:
    mags = sol.solution_file.ruptures.set_index("Rupture Index")["Magnitude"]
    return pd.Series(np.where(mags < below, scale, 1.0), index=mags.index)


def test_series_mul_below_magnitude(puysegur_small_fixture):
    sol = puysegur_small_fixture
    median_mag = sol.solution_file.ruptures["Magnitude"].median()
    factor = magnitude_factor(sol, below=median_mag, scale=0.5)
    assert (factor == 0.5).any() and (factor == 1.0).any(), "threshold should split the ruptures"
    new = sol * factor
    expected = rates_by_id(sol) * factor.reindex(rates_by_id(sol).index)
    np.testing.assert_allclose(rates_by_id(new), expected, rtol=1e-6)


def test_series_order_independent(puysegur_small_fixture):
    sol = puysegur_small_fixture
    factor = magnitude_factor(sol)
    shuffled = factor.sample(frac=1, random_state=42)
    assert not shuffled.index.equals(factor.index)
    pd.testing.assert_series_equal(rates_by_id(sol * shuffled), rates_by_id(sol * factor))


def test_series_add(puysegur_small_fixture):
    sol = puysegur_small_fixture
    ids = rates_by_id(sol).index
    new = sol + pd.Series(0.001, index=ids)
    np.testing.assert_allclose(rates_by_id(new), rates_by_id(sol) + 0.001, rtol=1e-6)


def test_series_missing_id_raises(puysegur_small_fixture):
    factor = magnitude_factor(puysegur_small_fixture)
    with pytest.raises(ValueError, match="rupture"):
        puysegur_small_fixture * factor.iloc[1:]


def test_series_extra_id_raises(puysegur_small_fixture):
    factor = magnitude_factor(puysegur_small_fixture)
    extra = pd.concat([factor, pd.Series([1.0], index=[factor.index.max() + 1])])
    with pytest.raises(ValueError, match="rupture"):
        puysegur_small_fixture * extra


def test_series_duplicate_id_raises(puysegur_small_fixture):
    factor = magnitude_factor(puysegur_small_fixture)
    dup = pd.concat([factor, factor.iloc[:1]])
    with pytest.raises(ValueError, match="rupture"):
        puysegur_small_fixture * dup


def test_series_on_gapped_ids(puysegur_small_fixture):
    sol = puysegur_small_fixture
    ids = sol.solution_file.rupture_rates["Rupture Index"].tolist()
    filtered = InversionSolution.filter_solution(sol, ids[::2])
    kept = rates_by_id(filtered).index
    factor = pd.Series(np.arange(1, len(kept) + 1, dtype=float), index=kept)
    new = filtered * factor
    np.testing.assert_allclose(rates_by_id(new), rates_by_id(filtered) * factor.reindex(kept), rtol=1e-6)


def test_series_on_left_defers_to_solution(puysegur_small_fixture):
    sol = puysegur_small_fixture
    factor = magnitude_factor(sol)
    left = factor * sol
    assert type(left) is InversionSolution
    pd.testing.assert_series_equal(rates_by_id(left), rates_by_id(sol * factor))
    with pytest.raises(TypeError):
        factor / sol


# ---------------------------------------------------------------------------
# Task 3: InversionSolution operands
# ---------------------------------------------------------------------------

FIXTURES = pathlib.Path(__file__).parent.parent / "fixtures"


def with_modified_tables(
    sol: InversionSolution,
    ruptures: pd.DataFrame,
    rates: pd.DataFrame,
    indices: pd.DataFrame | None = None,
) -> InversionSolution:
    new = InversionSolution()
    new.solution_file.set_props(
        rates=rates,
        ruptures=ruptures,
        indices=sol.solution_file.indices.copy() if indices is None else indices,
        fault_sections=sol.solution_file.fault_sections.copy(),
        average_slips=sol.solution_file.average_slips.copy(),
    )
    new.solution_file._archive_path = sol.solution_file.archive_path
    return new


def test_add_two_solutions(puysegur_small_fixture):
    sol = puysegur_small_fixture
    np.testing.assert_allclose(rates_by_id(sol + sol), rates_by_id(sol * 2), rtol=1e-6)


def test_mean_of_three(puysegur_small_fixture):
    sol = puysegur_small_fixture
    mean = (sol + sol * 2 + sol * 3) / 3
    assert type(mean) is InversionSolution
    np.testing.assert_allclose(rates_by_id(mean), rates_by_id(sol * 2), rtol=1e-6)


def test_sub_solutions(puysegur_small_fixture):
    sol = puysegur_small_fixture
    np.testing.assert_allclose(rates_by_id(sol * 3 - sol), rates_by_id(sol * 2), rtol=1e-6)


def test_mul_and_div_solutions(puysegur_small_fixture):
    sol = puysegur_small_fixture
    np.testing.assert_allclose(rates_by_id(sol * sol), rates_by_id(sol) ** 2, rtol=1e-5)
    nonzero = sol + 0.001  # fixture has zero rates; 0/0 would (correctly) raise
    np.testing.assert_allclose(rates_by_id((nonzero * 4) / (nonzero * 2)), 2.0, rtol=1e-6)


def test_add_same_archive_loaded_twice():
    path = FIXTURES / "PuysegurSmallSolution_compat.zip"
    a = InversionSolution.from_archive(path)
    b = InversionSolution.from_archive(path)
    np.testing.assert_allclose(rates_by_id(a + b), rates_by_id(a) * 2, rtol=1e-6)


def test_compat_plus_non_compat():
    a = InversionSolution.from_archive(FIXTURES / "CrustalSmallSolution_compat.zip")
    b = InversionSolution.from_archive(FIXTURES / "CrustalSmallSolution_non_compat.zip")
    expected = rates_by_id(a) + rates_by_id(b).reindex(rates_by_id(a).index)
    np.testing.assert_allclose(rates_by_id(a + b), expected, rtol=1e-6)


def test_ruptures_check_ignores_row_order(puysegur_small_fixture):
    sol = puysegur_small_fixture
    ruptures = sol.solution_file.ruptures.sample(frac=1, random_state=1).reset_index(drop=True)
    rates = sol.solution_file.rupture_rates.sample(frac=1, random_state=2).reset_index(drop=True)
    other = with_modified_tables(sol, ruptures, rates)
    np.testing.assert_allclose(rates_by_id(sol + other), rates_by_id(sol) * 2, rtol=1e-6)


def test_different_rupture_ids_raises(puysegur_small_fixture):
    sol = puysegur_small_fixture
    ids = sol.solution_file.rupture_rates["Rupture Index"].tolist()
    filtered = InversionSolution.filter_solution(sol, ids[:5])
    with pytest.raises(ValueError, match="rupture ids"):
        sol + filtered
    with pytest.raises(ValueError, match="rupture ids"):
        filtered + sol


def test_different_magnitudes_same_rupture_set_combine(puysegur_small_fixture):
    # e.g. branches with different magnitude scaling on the same rupture set
    sol = puysegur_small_fixture
    ruptures = sol.solution_file.ruptures.copy()
    ruptures["Magnitude"] = ruptures["Magnitude"] + 0.1
    other = with_modified_tables(sol, ruptures, sol.solution_file.rupture_rates.copy())
    mean = (sol + other) / 2
    np.testing.assert_allclose(rates_by_id(mean), rates_by_id(sol), rtol=1e-6)
    pd.testing.assert_frame_equal(mean.solution_file.ruptures, sol.solution_file.ruptures)  # left magnitudes kept


def test_ruptures_table_dtype_ignored(puysegur_small_fixture):
    sol = puysegur_small_fixture
    ruptures = sol.solution_file.ruptures.astype({"Magnitude": "float64", "Area (m^2)": "float64"})
    other = with_modified_tables(sol, ruptures, sol.solution_file.rupture_rates.copy())
    np.testing.assert_allclose(rates_by_id(sol + other), rates_by_id(sol) * 2, rtol=1e-6)


def test_indices_dtype_and_row_order_ignored(puysegur_small_fixture):
    sol = puysegur_small_fixture
    indices = sol.solution_file.indices.astype("float64").sample(frac=1, random_state=3).reset_index(drop=True)
    other = with_modified_tables(
        sol, sol.solution_file.ruptures.copy(), sol.solution_file.rupture_rates.copy(), indices
    )
    np.testing.assert_allclose(rates_by_id(sol + other), rates_by_id(sol) * 2, rtol=1e-6)


def test_different_section_membership_raises(puysegur_small_fixture):
    sol = puysegur_small_fixture
    indices = sol.solution_file.indices.copy()
    indices.loc[indices.index[0], "# 1"] = indices["# 1"].iloc[0] + 1
    other = with_modified_tables(
        sol, sol.solution_file.ruptures.copy(), sol.solution_file.rupture_rates.copy(), indices
    )
    with pytest.raises(ValueError, match="fault sections"):
        sol + other


def test_branch_solution_operands_return_plain(puysegur_small_fixture):
    sol = puysegur_small_fixture
    b1 = BranchInversionSolution.new_branch_solution(sol, None, "PUY", "RS1")  # type: ignore[arg-type]
    b2 = BranchInversionSolution.new_branch_solution(sol, None, "PUY", "RS1")  # type: ignore[arg-type]
    assert type(b1 + b2) is InversionSolution
    assert type(b1 * 0.5) is InversionSolution


def test_left_archive_path_kept(puysegur_small_fixture):
    a = InversionSolution.from_archive(FIXTURES / "CrustalSmallSolution_compat.zip")
    b = InversionSolution.from_archive(FIXTURES / "CrustalSmallSolution_non_compat.zip")
    assert (a + b).solution_file.archive_path == a.solution_file.archive_path
    assert (b + a).solution_file.archive_path == b.solution_file.archive_path


# ---------------------------------------------------------------------------
# Task 4: FaultSystemSolution blocks rate arithmetic
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "expr",
    [
        lambda s: s + 1,
        lambda s: s - 0,
        lambda s: s * 2,
        lambda s: s / 2,
        lambda s: 2 * s,
        lambda s: 1 + s,
        lambda s: s + s,
    ],
)
def test_fss_arithmetic_blocked(puysegur_small_fss_fixture, expr):
    with pytest.raises(TypeError, match="not supported on FaultSystemSolution"):
        expr(puysegur_small_fss_fixture)


def test_inversion_solution_with_fss_operand_blocked(puysegur_small_fixture, puysegur_small_fss_fixture):
    with pytest.raises(TypeError, match="not supported on FaultSystemSolution"):
        puysegur_small_fixture + puysegur_small_fss_fixture
    with pytest.raises(TypeError, match="not supported on FaultSystemSolution"):
        puysegur_small_fixture - puysegur_small_fss_fixture


# ---------------------------------------------------------------------------
# Final review fixes
# ---------------------------------------------------------------------------


def test_result_from_buffer_loaded_solution_can_be_archived(tmp_path):
    buffer = io.BytesIO((FIXTURES / "PuysegurSmallSolution_compat.zip").read_bytes())
    sol = InversionSolution.from_archive(buffer)
    new = sol * 2
    path = tmp_path / "doubled.zip"
    new.to_archive(str(path))
    reloaded = InversionSolution.from_archive(path)
    np.testing.assert_allclose(rates_by_id(reloaded), rates_by_id(sol) * 2, rtol=1e-6)
