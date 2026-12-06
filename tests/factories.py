"""Fabrique de baux pour les tests (valeurs par défaut réalistes, surchargeables)."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Optional

from src.domain.lease import Lease, LeaseType
from src.domain.measures import Area, Volume
from src.domain.money import Money
from src.domain.parties import PhysicalGuarantor, Tenant, VisaleGuarantor
from src.domain.period import Period
from src.domain.premises import Property, Room
from src.domain.rent import ChargeKind, Charges, Rent
from src.domain.rent_index import RentIndex


def make_rent(base: str = "320", **charges: str) -> Rent:
    items = {
        ChargeKind.SANITATION: "2",
        ChargeKind.WATER: "5",
        ChargeKind.HEATING: "0",
        ChargeKind.ELECTRICITY: "67",
        ChargeKind.INTERNET: "6",
        ChargeKind.CLEANING: "8.5",
    }
    items.update({ChargeKind[k.upper()]: v for k, v in charges.items()})
    return Rent(
        base=Money.of(base),
        charges=Charges({kind: Money.of(v) for kind, v in items.items()}),
    )


def physical_guarantor() -> PhysicalGuarantor:
    return PhysicalGuarantor(
        full_name="Paul Martin",
        address="3 rue des Lilas, 35000 Rennes",
        birth_date="1 janvier 1970",
        birth_place="Nantes",
    )


def visale_guarantor() -> VisaleGuarantor:
    return VisaleGuarantor(visa_number="V123", contract_number="C456", issue_date="01/08/2025")


def make_lease(
    arrival: date = date(2025, 9, 10),
    departure: Optional[date] = None,
    **overrides: Any,
) -> Lease:
    """Par défaut, bail meublé d'un an : fin du contrat la veille de l'anniversaire de l'arrivée."""
    try:
        anniversary = arrival.replace(year=arrival.year + 1)
    except ValueError:  # arrivée un 29 février
        anniversary = arrival.replace(year=arrival.year + 1, day=28)
    contractual_end = overrides.pop("contractual_end", anniversary - timedelta(days=1))
    lease = Lease(
        id="lease-1",
        tenant=Tenant(
            full_name="Jeanne Dupont",
            email="jeanne@example.com",
            birth_date="2 mars 2003",
            birth_place="Brest",
        ),
        property=Property(
            id="property-1",
            address="8 rue Exemple, 75011 Paris",
            living_area=Area(Decimal("95.5")),
            designation="Appartement T5",
        ),
        room=Room(name="Chambre 2", area=Area(Decimal("9.10")), volume=Volume(Decimal("23.29")), location="au premier étage"),
        rent=make_rent(),
        lease_type=LeaseType.FURNISHED,
        occupancy=Period(arrival, departure),
        guarantor=physical_guarantor(),
        contractual_end=contractual_end,
    )
    return replace(lease, **overrides) if overrides else lease


def rent_index(year: int = 2026, quarter: int = 2, value: str = "145.50", published: date = date(2026, 7, 15)) -> RentIndex:
    """IRL inventé (les vraies valeurs n'ont pas d'importance pour les tests)."""
    return RentIndex(year, quarter, Decimal(value), published)
