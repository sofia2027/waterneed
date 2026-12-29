import numpy as np
import pandas as pd
import pytest

from waterneed import ranges


@pytest.fixture
def simple(monkeypatch):
    """Widths that can be checked by hand: 0.4 for a town of 1,000 people, 0.2 for 100,000, and twice as much upwards."""
    size = np.log([1e3, 1e5])
    table = {reason: (size, np.array([0.4, 0.2]), np.array([0.8, 0.4]), power)
             for reason, power in (("age", 0.5), ("area", 0.0), ("map", 0.0), ("moved", 1.0))}
    monkeypatch.setattr(ranges, "_table", lambda: table)


def part(**more):
    """A whole town with its own number and count of this year. Each test changes one thing."""
    row = dict(country="PL", people=1000.0, weight=100.0, basis=7, own=True, basis_people=1000.0, litres_years=0, counted=True, count_years=0, inside=1.0)
    return row | more


def factors(*parts):
    return ranges.around(pd.DataFrame(list(parts)))


def test_the_width_between_two_sizes(simple):
    assert ranges.width("area", 1000).tolist() == [0.4, 0.8]
    assert ranges.width("area", 10_000) == pytest.approx([0.3, 0.6])  # half way on the scale 1,000, 10,000, 100,000
    assert ranges.width("area", 5).tolist() == [0.4, 0.8]
    assert ranges.width("area", 1e9).tolist() == [0.2, 0.4]


def test_the_width_grows_with_the_years(simple):
    assert ranges.width("age", 1000, 4) == pytest.approx([0.8, 1.6])
    assert ranges.width("moved", 1000, 3) == pytest.approx([1.2, 2.4])
    assert ranges.width("moved", 1000, 0).tolist() == [0, 0]


def test_a_town_with_its_own_number_of_this_year(simple):
    assert factors(part()) == pytest.approx((np.exp(-0.4), np.exp(0.8)))  # a number is always at least one year away
    assert factors(part(litres_years=4)) == pytest.approx((np.exp(-0.8), np.exp(1.6)))


def test_the_number_of_a_wider_place_is_less_sure(simple):
    low, high = factors(part(own=False, basis_people=100_000.0))
    assert (np.log(low), np.log(high)) == pytest.approx((-np.hypot(0.2, 0.4 * 0.99), np.hypot(0.4, 0.8 * 0.99)))


def test_the_whole_place_is_as_sure_as_its_number(simple):
    whole = factors(part(own=False, people=100_000.0, basis_people=100_000.0))
    assert whole == pytest.approx((np.exp(-0.2), np.exp(0.4)))


def test_an_old_count_and_people_from_the_map(simple):
    low, _ = factors(part(count_years=2))
    assert np.log(low) == pytest.approx(-np.hypot(0.4, 0.8))
    low, _ = factors(part(counted=False, count_years=2))
    assert np.log(low) == pytest.approx(-np.hypot(0.4, 0.4))


def test_a_part_of_a_town(simple):
    low, _ = factors(part(inside=0.25, basis_people=4000.0))
    assert np.log(low) == pytest.approx(-np.sqrt(0.4 ** 2 + 2 * (0.4 * 0.75) ** 2))  # its litres and its people


def test_own_litres_leave_the_people(simple):
    assert factors(part(basis=0, own=False)) == (1.0, 1.0)
    assert factors(part(basis=0, own=False, counted=False)) == pytest.approx((np.exp(-0.4), np.exp(0.8)))


def test_countries_are_independent_and_the_large_one_counts_more(simple):
    low, _ = factors(part(weight=30.0), part(country="DE", basis=8, weight=10.0))
    assert np.log(low) == pytest.approx(-np.hypot(0.75 * 0.4, 0.25 * 0.4))


def test_the_towns_of_one_country_are_taken_together(simple):
    low, _ = factors(*(part(basis=i, weight=1.0) for i in range(1, 101)))
    assert np.log(low) == pytest.approx(-0.2)  # 100,000 people


def test_nobody_has_no_range(simple):
    assert factors(part(weight=0.0, people=0.0)) == (1.0, 1.0)


def test_the_measured_widths():
    for reason in ("age", "area", "map", "moved"):
        wide = np.array([ranges.width(reason, n) for n in (1e3, 1e4, 1e5, 1e6, 1e7)])
        assert (np.diff(wide, axis=0) <= 0).all()  # more people, never a wider range
        assert (wide > 0).all() and (wide < 1.1).all()
    assert ranges.width("area", 5000)[1] > ranges.width("age", 5000)[1]  # the own number is better than the one of the country


def test_the_regions_of_one_country_change_together(simple):
    """Two halves with one number each are as sure as the whole country with one number."""
    halves = factors(*(part(own=False, basis=i, people=50_000.0, basis_people=50_000.0, weight=1.0) for i in (1, 2)))
    assert np.log(halves[0]) == pytest.approx(-0.2)  # as for 100,000 people
    mixed = factors(part(people=50_000.0, weight=1.0), part(own=False, basis=9, people=1000.0, basis_people=50_000.0, weight=1.0))
    assert np.log(mixed[0]) == pytest.approx(-np.hypot(0.2, 0.5 * 0.4 * 0.98))  # and the number of the region for a small town in it
