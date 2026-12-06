from datetime import date

import pytest

from src.domain.rent_index import NoPublishedRentIndex, RentIndex, reference_index
from tests.factories import rent_index

Q1 = rent_index(quarter=1, value="144.00", published=date(2026, 4, 16))
Q2 = rent_index(quarter=2, value="145.00", published=date(2026, 7, 12))
Q3 = rent_index(quarter=3, value="146.00", published=date(2026, 10, 16))


class TestReferenceIndex:
    def test_last_index_published_on_the_signing_day(self):
        assert reference_index([Q3, Q1, Q2], on=date(2026, 12, 6)) == Q3

    def test_an_index_published_after_signing_does_not_count(self):
        assert reference_index([Q1, Q2, Q3], on=date(2026, 10, 15)) == Q2

    def test_an_index_published_on_the_signing_day_counts(self):
        assert reference_index([Q1, Q2, Q3], on=date(2026, 10, 16)) == Q3

    def test_no_published_index_is_an_error(self):
        with pytest.raises(NoPublishedRentIndex):
            reference_index([Q3], on=date(2026, 1, 1))

    def test_quarter_is_checked(self):
        with pytest.raises(ValueError, match="Trimestre"):
            RentIndex(2026, 5, Q1.value, Q1.published)
