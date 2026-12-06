"""Le bail : agrégat racine du domaine."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import List, Optional

from src.domain.errors import InvalidLease
from src.domain.money import Money
from src.domain.parties import Guarantor, Tenant
from src.domain.period import Month, Period
from src.domain.premises import Property, Room
from src.domain.receipt import Receipt, ReceiptKind
from src.domain.rent import Rent, RentShare

SECURITY_DEPOSIT_IN_MONTHS_OF_RENT = 2  # « deux loyers hors charges », clause du bail
CAUTION_YEARS = 8  # durée de l'engagement de la caution, écrite dans le modèle d'acte (« 8 ans »)


class LeaseType(Enum):
    """Type de bail meublé. La différence métier est une donnée : durée et reconduction."""

    FURNISHED = (12, True)
    STUDENT = (9, False)

    def __init__(self, duration_months: int, tacitly_renewable: bool) -> None:
        self.duration_months = duration_months
        self.tacitly_renewable = tacitly_renewable


@dataclass(frozen=True)
class Lease:
    """Bail d'une chambre en colocation meublée.

    Agrégat racine : toute question métier sur un bail (dépôt de garantie, prorata, quittances)
    passe par lui, pas par les use cases ni les adaptateurs.
    """

    id: str
    tenant: Tenant
    property: Property
    room: Room
    rent: Rent
    lease_type: LeaseType
    occupancy: Period
    guarantor: Optional[Guarantor] = None
    contractual_end: Optional[date] = None  # date de fin écrite dans le contrat
    special_rent_clause: str = ""  # mention spéciale sur le loyer, recopiée dans le bail

    def __post_init__(self) -> None:
        if not self.id:
            raise InvalidLease("Le bail doit avoir un identifiant")
        if self.contractual_end is not None and self.contractual_end < self.occupancy.start:
            raise InvalidLease(
                f"Fin du contrat ({self.contractual_end}) antérieure à l'arrivée ({self.occupancy.start})"
            )

    # -- Signature du bail ---------------------------------------------------------------

    @property
    def security_deposit(self) -> Money:
        return self.rent.base * SECURITY_DEPOSIT_IN_MONTHS_OF_RENT

    @property
    def move_in_month(self) -> Month:
        return Month.of(self.occupancy.start)

    @property
    def first_month_days(self) -> int:
        """Jours occupés le mois d'arrivée, jour d'arrivée compris."""
        return self.move_in_month.days - self.occupancy.start.day + 1

    @property
    def first_month_share(self) -> RentShare:
        """Premier mois au prorata temporis, tel qu'annoncé dans le bail."""
        return self.rent.prorated(self.first_month_days, self.move_in_month.days)

    @property
    def amount_due_at_signing(self) -> Money:
        """Versé à la remise des clés : premier mois au prorata + dépôt de garantie."""
        return self.first_month_share.total + self.security_deposit

    @property
    def caution_cap(self) -> Money:
        """Plafond de l'engagement de la caution (art. 2297 C. civ. : montant exigé en lettres et en
        chiffres) : loyer charges comprises sur toute la durée de l'engagement, arrondi à l'euro inférieur
        (jamais de centimes : la mention que le garant recopie reste courte)."""
        return (self.rent.total * (12 * CAUTION_YEARS)).whole_euros()

    def requires_caution_act(self) -> bool:
        return self.guarantor is not None and self.guarantor.requires_caution_act()

    # -- Quittances ----------------------------------------------------------------------

    def receipt_for(self, month: Month) -> Optional[Receipt]:
        """Quittance du mois, ou None si le logement n'était pas occupé ce mois-là.

        Une seule règle : la part due est le loyer au prorata des jours occupés dans le mois.
        Mois complet, mois d'arrivée et mois de départ en sont des cas particuliers.
        """
        overlap = self.occupancy.overlap(month)
        if overlap is None:
            return None
        first, last = overlap
        occupied_days = (last - first).days + 1
        if occupied_days == month.days:
            share = self.rent.full_month()
        else:
            share = self.rent.prorated(occupied_days, month.days)
        return Receipt(
            month=month,
            first_day=first.day,
            last_day=last.day,
            share=share,
            kind=self._receipt_kind(month),
        )

    def receipts_for_year(self, year: int) -> List[Receipt]:
        return [r for r in (self.receipt_for(m) for m in Month.all_of(year)) if r is not None]

    def months_after_departure(self, year: int) -> List[Month]:
        """Mois de l'année entièrement postérieurs au départ : aucune quittance ne doit y exister."""
        return [m for m in Month.all_of(year) if self.occupancy.is_over_before(m)]

    def _receipt_kind(self, month: Month) -> ReceiptKind:
        if self.occupancy.ends_in(month):
            return ReceiptKind.MOVE_OUT
        if self.occupancy.starts_in(month):
            return ReceiptKind.MOVE_IN
        return ReceiptKind.FULL_MONTH
