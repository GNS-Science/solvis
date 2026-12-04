import os
import pathlib
import time

import solvis
from solvis.filter import FilterRuptureIds, FilterSubsectionIds
from solvis.solution import SolutionParticipation

folder = pathlib.Path(os.path.realpath(__file__)).parent

single_sol = folder.parent / "fixtures" / "TinyInversionSolution" / "TinyInversionSolution.zip"

print(single_sol.absolute())
assert single_sol.exists()

TARGET_FAULTS = ['Masterton', 'Ohariu']


def original_rupture_filter(solution, rids):
    df0 = solution.model.rs_with_rupture_rates.copy()
    df0 = df0[df0["Rupture Index"].isin(rids)]
    return df0


def faster_rupture_filter(solution, rids):
    df0 = solution.model.rs_with_rupture_rates.copy()
    # df0.section = df0.section.astype('int32')
    # print(f'df0 copy/dtype took : {t1-t0} seconds')
    df0 = df0.set_index('Rupture Index')
    # ssids = np.array(subsection_ids, dtype='int32')
    return df0.loc[rids]


def test_rupture_filtering_options():
    solution = solvis.InversionSolution.from_archive(single_sol)

    # this is needed so the property is cached for both timing tests
    df0 = solution.model.rs_with_rupture_rates  # noqa

    rids = list(FilterRuptureIds(solution).for_parent_fault_names(TARGET_FAULTS))

    t0 = time.perf_counter()
    fs0 = faster_rupture_filter(solution, rids)
    t1 = time.perf_counter()
    print(f'fastest rupture filter .loc took : {t1 - t0} seconds')
    print(fs0)
    print()

    t2 = time.perf_counter()
    fs1 = original_rupture_filter(solution, rids)
    t3 = time.perf_counter()

    print(f'current rupture filter .loc took : {t3 - t2} seconds')
    print(fs1)
    print()

    # new way MUST be faster * 2.5
    # assert t3 - t2 > (t1 - t0) * 2.5
    old_rates = fs1.pivot_table(values="Annual Rate", index=['section'], aggfunc='sum')
    # print(old_rates)

    new_rates = fs0.pivot_table(values="Annual Rate", index=['section'], aggfunc='sum')
    # print(new_rates)
    assert old_rates["Annual Rate"].all() == new_rates["Annual Rate"].all()
    # assert 0


# @pytest.mark.performance
def test_section_performance():
    solution = solvis.InversionSolution.from_archive(single_sol)

    # RATE_COLUMN = "Annual Rate"
    # this is needed so the property is cached for both timing tests
    df0 = solution.model.rs_with_rupture_rates.copy()  # noqa

    def process_1(solution):

        t0 = time.perf_counter()

        ruptures = FilterRuptureIds(solution).for_parent_fault_names(TARGET_FAULTS)
        # .for_magnitude(5, 8.2)

        t01 = time.perf_counter()
        print(f'filter ruptures took {t01 - t0} seconds')

        # # get rupture fault sections (rs) with rates for those ruptures
        # df0 = solution.model.rs_with_rupture_rates

        # rupture_sections_df = df0[df0["Rupture Index"].isin(ruptures)]
        # rupture_ids = list(rupture_sections_df["Rupture Index"].unique())

        # print(f' {len(ruptures)} unique ruptures...')
        # print(f"rupture_sections_df shape: {rupture_sections_df.shape}")

        # t1 = time.perf_counter()
        # print(f'rupture_sections_df took {t1-t0} seconds')

        return ruptures

    def process_2(solution, rupture_ids):
        t1 = time.perf_counter()

        subsection_ids = FilterSubsectionIds(solution).for_rupture_ids(rupture_ids)
        print(f' {len(subsection_ids)} rupture subsections...')

        print(f'rupture subsections: {len(subsection_ids)}')

        t2 = time.perf_counter()
        print(f'filter rupture subsections took : {t2 - t1} seconds')

        section_rates = SolutionParticipation(solution).section_participation_rates(
            list(subsection_ids)
        )  # , list(rupture_ids))

        t3 = time.perf_counter()
        print(f'section rates took {t3 - t2} seconds')
        print(f"section_rates shape: {section_rates.shape}")

    for _pass in range(2):
        print(f'pass: 1.{_pass}')
        print('===========')

        rupture_ids = process_1(solution)
        print()

    print(list(rupture_ids))

    for _pass in range(1):
        print(f'pass: 2.{_pass}')
        print('===========')

        process_2(solution, rupture_ids)
        print()

    # assert 0
    """
     21 unique ruptures...
    rupture_sections_df shape: (666, 8)
    rupture_sections_df took 11.17839854164049 seconds
    rupture subsections: 179
    filter rupture subsections took : 0.10153115028515458 seconds
    section rates took 7.005476752761751 seconds
    section_rates shape: (179, 1)
    """
