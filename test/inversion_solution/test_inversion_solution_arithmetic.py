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
