"""Tests for rate arithmetic on InversionSolution (issue #86)."""

import operator

import numpy as np
import pandas as pd
import pytest

from solvis import InversionSolution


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
