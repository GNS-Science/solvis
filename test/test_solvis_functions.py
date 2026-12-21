import pandas as pd
import pytest

import solvis.utils


def test_mfd_hist(crustal_small_fss_fixture, crustal_solution_fixture):
    mfd = solvis.utils.mfd_hist(crustal_small_fss_fixture.model.ruptures_with_rupture_rates, "rate_weighted_mean")
    assert mfd.loc[pd.Interval(left=7.0, right=7.1)] == pytest.approx(0.0011956305)

    mfd = solvis.utils.mfd_hist(crustal_solution_fixture.model.ruptures_with_rupture_rates)
    assert mfd.loc[pd.Interval(left=7.1, right=7.2)] == pytest.approx(0.0018980678)


@pytest.mark.parametrize("dtype", ["float64", "Float32"])
def test_mfd_hist_includes_empty_bins(dtype):
    ruptures = pd.DataFrame({"Magnitude": [7.05, 7.05, 7.35], "Annual Rate": pd.array([0.25, 0.5, 0.125], dtype=dtype)})
    mfd = solvis.utils.mfd_hist(ruptures)

    assert len(mfd) == 49
    assert list(mfd.index) == list(mfd.index.categories)
    assert mfd.index[0] == pd.Interval(5.0, 5.1)
    assert mfd.index[-1] == pd.Interval(9.8, 9.9)
    assert mfd.dtype == dtype

    assert not mfd.isna().any()
    assert mfd[mfd > 0].to_dict() == {pd.Interval(7.0, 7.1): 0.75, pd.Interval(7.3, 7.4): 0.125}

    # cumulative MFD is defined for every bin
    cumulative = mfd.loc[::-1].cumsum().loc[::-1]
    assert cumulative.loc[pd.Interval(7.1, 7.2)] == 0.125


def test_mfd_hist_no_ruptures():
    ruptures = pd.DataFrame({"Magnitude": [], "Annual Rate": []}, dtype="float64")
    mfd = solvis.utils.mfd_hist(ruptures)
    assert len(mfd) == 49
    assert (mfd == 0).all()
