"""Quittance de loyer d'un mois."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum

from src.domain.period import Month
from src.domain.rent import RentShare


# Les quittances sont émises le 8 du mois : le loyer est payable avant le 5 (clause du bail),
# la quittance atteste un paiement reçu.
RECEIPT_ISSUE_DAY = 8


class ReceiptKind(Enum):
    FULL_MONTH = "mois complet"
    MOVE_IN = "mois d'arrivée"
    MOVE_OUT = "mois de départ"  # y compris arrivée et départ dans le même mois


@dataclass(frozen=True)
class Receipt:
    """Ce qui a été payé pour un mois : période couverte et somme due."""

    month: Month
    first_day: int
    last_day: int
    share: RentShare
    kind: ReceiptKind

    def __post_init__(self) -> None:
        if not 1 <= self.first_day <= self.last_day <= self.month.days:
            raise ValueError(f"Période de quittance invalide : {self.first_day}-{self.last_day} {self.month}")

    @property
    def issue_date(self) -> date:
        return date(self.month.year, self.month.month, RECEIPT_ISSUE_DAY)

    @property
    def occupied_days(self) -> int:
        return self.last_day - self.first_day + 1

    @property
    def is_prorated(self) -> bool:
        return self.occupied_days < self.month.days
