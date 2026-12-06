from datetime import date
from decimal import Decimal
from fractions import Fraction

import pytest

from src.domain.errors import InvalidLease
from src.domain.money import Money
from src.domain.period import Month, Period


class TestMoney:
    def test_is_exact_where_float_is_not(self):
        assert Money.of(0.1) + Money.of(0.2) == Money.of("0.30")

    def test_rounds_half_up_to_the_cent(self):
        assert Money.of("2.345").amount == Decimal("2.35")
        assert Money.of("2.344").amount == Decimal("2.34")

    def test_multiplies_by_an_exact_fraction(self):
        assert Money.of("408.5") * Fraction(21, 30) == Money.of("285.95")

    def test_whole_euros_rounds_down(self):
        assert Money.of("39247.99").whole_euros() == Money.of(39247)
        assert Money.of("39247.99").whole_euros().in_whole_figures() == "39247"

    def test_whole_figures_refuse_cents(self):
        with pytest.raises(ValueError):
            Money.of("12.50").in_whole_figures()

    def test_sums_and_formats(self):
        assert str(sum([Money.of(2), Money.of("8.5")])) == "10.50"


class TestMonth:
    def test_february_has_29_days_in_leap_years(self):
        assert Month(2028, 2).days == 29
        assert Month(2026, 2).days == 28

    def test_rejects_invalid_month(self):
        with pytest.raises(ValueError):
            Month(2026, 13)

    def test_lists_the_twelve_months_of_a_year(self):
        assert [m.month for m in Month.all_of(2026)] == list(range(1, 13))


class TestPeriod:
    def test_overlap_of_an_open_period(self):
        period = Period(date(2025, 9, 10))
        assert period.overlap(Month(2025, 9)) == (date(2025, 9, 10), date(2025, 9, 30))
        assert period.overlap(Month(2025, 10)) == (date(2025, 10, 1), date(2025, 10, 31))
        assert period.overlap(Month(2025, 8)) is None

    def test_overlap_when_arrival_and_departure_share_a_month(self):
        period = Period(date(2026, 3, 5), date(2026, 3, 20))
        assert period.overlap(Month(2026, 3)) == (date(2026, 3, 5), date(2026, 3, 20))

    def test_departure_before_arrival_is_rejected(self):
        with pytest.raises(InvalidLease):
            Period(date(2026, 3, 5), date(2026, 3, 1))

    def test_is_over_before_a_month_after_departure(self):
        period = Period(date(2025, 9, 10), date(2026, 6, 15))
        assert not period.is_over_before(Month(2026, 6))
        assert period.is_over_before(Month(2026, 7))


@pytest.mark.parametrize(
    "value, expected",
    [
        ("80", "quatre-vingts euros"),
        ("81", "quatre-vingt-un euros"),
        ("71", "soixante et onze euros"),
        ("200", "deux cents euros"),
        ("1280", "mille deux cent quatre-vingts euros"),
        ("39216", "trente-neuf mille deux cent seize euros"),
        ("1", "un euro"),
        ("408.50", "quatre cent huit euros et cinquante centimes"),
        ("100.01", "cent euros et un centime"),
        ("2000000", "deux millions d'euros"),
    ],
)
def test_amount_in_words_follows_french_spelling(value, expected):
    assert Money.of(value).in_words() == expected
