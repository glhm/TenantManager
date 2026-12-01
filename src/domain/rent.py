"""Loyer, charges et part due pour un mois."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from fractions import Fraction
from typing import Mapping

from src.domain.errors import InvalidLease
from src.domain.money import Money


class ChargeKind(Enum):
    """Postes de provisions sur charges récupérables, tels que listés dans le bail."""

    SANITATION = "assainissement et ordures ménagères"
    WATER = "eau"
    HEATING = "chauffage"
    ELECTRICITY = "électricité"
    INTERNET = "wifi"
    CLEANING = "ménage des espaces communs"


@dataclass(frozen=True)
class Charges:
    """Provisions mensuelles sur charges, poste par poste."""

    items: Mapping[ChargeKind, Money] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if any(amount < Money.zero() for amount in self.items.values()):
            raise InvalidLease("Une provision sur charges ne peut pas être négative")

    def amount(self, kind: ChargeKind) -> Money:
        return self.items.get(kind, Money.zero())

    @property
    def total(self) -> Money:
        return sum(self.items.values(), Money.zero())


@dataclass(frozen=True)
class RentShare:
    """Somme due pour un mois (complet ou au prorata), décomposée en loyer et charges.

    Le total est la somme des deux parts : la quittance est cohérente au centime.
    """

    rent: Money
    charges: Money

    @property
    def total(self) -> Money:
        return self.rent + self.charges


@dataclass(frozen=True)
class Rent:
    """Loyer mensuel : loyer hors charges + provisions sur charges."""

    base: Money
    charges: Charges = field(default_factory=Charges)
    total_in_words: str = ""  # mention « en toutes lettres » exigée dans le bail, saisie dans Notion

    def __post_init__(self) -> None:
        if self.base <= Money.zero():
            raise InvalidLease("Le loyer hors charges doit être positif")

    @property
    def total(self) -> Money:
        return self.base + self.charges.total

    def full_month(self) -> RentShare:
        return RentShare(rent=self.base, charges=self.charges.total)

    def prorated(self, occupied_days: int, days_in_month: int) -> RentShare:
        """Part due au prorata temporis : montant × jours occupés / jours du mois."""
        if not 0 < occupied_days <= days_in_month:
            raise ValueError(f"Jours occupés invalides : {occupied_days}/{days_in_month}")
        ratio = Fraction(occupied_days, days_in_month)
        return RentShare(rent=self.base * ratio, charges=self.charges.total * ratio)
