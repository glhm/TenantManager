from datetime import date

import pytest

from src.domain.errors import InvalidLease
from src.domain.lease import LeaseType
from src.domain.money import Money
from src.domain.parties import PhysicalGuarantor, Tenant
from src.domain.period import Month
from src.domain.receipt import ReceiptKind
from src.domain.rent import Charges, ChargeKind, Rent
from tests.factories import make_lease, make_rent, visale_guarantor


class TestRent:
    def test_total_is_base_plus_every_charge(self):
        rent = make_rent()
        assert rent.charges.total == Money.of("88.5")
        assert rent.total == Money.of("408.5")

    def test_prorated_share_sums_exactly(self):
        share = make_rent().prorated(21, 30)
        assert share.rent == Money.of("224.00")
        assert share.charges == Money.of("61.95")
        assert share.total == share.rent + share.charges

    def test_rejects_non_positive_rent_and_negative_charges(self):
        with pytest.raises(InvalidLease):
            Rent(base=Money.zero())
        with pytest.raises(InvalidLease):
            Charges({ChargeKind.WATER: Money.of(-1)})


class TestSigning:
    def test_security_deposit_is_two_months_of_rent_without_charges(self):
        assert make_lease().security_deposit == Money.of(640)

    def test_caution_cap_is_the_rent_with_charges_over_the_eight_years_of_the_act(self):
        assert make_lease().caution_cap == Money.of("408.50") * 96
        assert make_lease().caution_cap == Money.of(39216)

    def test_caution_cap_never_has_cents_it_is_rounded_down(self):
        lease = make_lease(rent=make_rent(base="320.33"))  # 408,83 × 96 = 39247,68
        assert lease.caution_cap == Money.of(39247)

    def test_first_month_is_prorated_from_the_arrival_day_included(self):
        lease = make_lease(arrival=date(2025, 9, 10))  # 21 jours sur 30
        assert lease.first_month_days == 21
        assert lease.first_month_share.total == Money.of("285.95")
        assert lease.amount_due_at_signing == Money.of("925.95")

    def test_physical_guarantor_requires_a_caution_act_but_visale_does_not(self):
        assert make_lease().requires_caution_act()
        assert not make_lease(guarantor=visale_guarantor()).requires_caution_act()
        assert not make_lease(guarantor=None).requires_caution_act()

    def test_lease_types_carry_duration_and_renewal(self):
        assert (LeaseType.FURNISHED.duration_months, LeaseType.FURNISHED.tacitly_renewable) == (12, True)
        assert (LeaseType.STUDENT.duration_months, LeaseType.STUDENT.tacitly_renewable) == (9, False)

    def test_people_must_have_a_name(self):
        with pytest.raises(InvalidLease):
            Tenant(full_name=" ")
        with pytest.raises(InvalidLease):
            PhysicalGuarantor(full_name="")


class TestReceipts:
    def test_no_receipt_before_arrival(self):
        assert make_lease(arrival=date(2025, 9, 10)).receipt_for(Month(2025, 8)) is None

    def test_move_in_month_is_prorated(self):
        receipt = make_lease(arrival=date(2025, 9, 10)).receipt_for(Month(2025, 9))
        assert receipt.kind is ReceiptKind.MOVE_IN
        assert (receipt.first_day, receipt.last_day) == (10, 30)
        assert receipt.share.total == Money.of("285.95")

    def test_full_month_is_not_prorated(self):
        receipt = make_lease().receipt_for(Month(2025, 10))
        assert receipt.kind is ReceiptKind.FULL_MONTH
        assert not receipt.is_prorated
        assert receipt.share.total == Money.of("408.5")

    def test_move_out_month_is_prorated_up_to_the_departure_day_included(self):
        lease = make_lease(departure=date(2026, 6, 15))  # 15 jours sur 30
        receipt = lease.receipt_for(Month(2026, 6))
        assert receipt.kind is ReceiptKind.MOVE_OUT
        assert (receipt.first_day, receipt.last_day) == (1, 15)
        assert receipt.share.rent == Money.of(160)
        assert receipt.share.charges == Money.of("44.25")

    def test_arrival_and_departure_in_the_same_month_count_only_occupied_days(self):
        lease = make_lease(arrival=date(2026, 3, 5), departure=date(2026, 3, 20))  # 16 jours sur 31
        receipt = lease.receipt_for(Month(2026, 3))
        assert (receipt.first_day, receipt.last_day) == (5, 20)
        assert receipt.share.rent == Money.of("165.16")

    def test_february_of_a_leap_year_counts_29_days(self):
        lease = make_lease(arrival=date(2028, 2, 15))  # 15 jours sur 29
        receipt = lease.receipt_for(Month(2028, 2))
        assert receipt.last_day == 29
        assert receipt.share.rent == Money.of("165.52")

    def test_receipts_of_a_year_stop_at_departure(self):
        lease = make_lease(arrival=date(2025, 9, 10), departure=date(2026, 6, 15))
        assert [r.month.month for r in lease.receipts_for_year(2025)] == [9, 10, 11, 12]
        assert [r.month.month for r in lease.receipts_for_year(2026)] == [1, 2, 3, 4, 5, 6]
        assert [m.month for m in lease.months_after_departure(2026)] == [7, 8, 9, 10, 11, 12]

    def test_ongoing_lease_has_no_month_after_departure(self):
        assert make_lease().months_after_departure(2026) == []
