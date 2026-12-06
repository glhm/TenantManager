"""Indice de référence des loyers (IRL, INSEE) : base de la révision annuelle du loyer."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable

from src.domain.errors import DomainError


class NoPublishedRentIndex(DomainError):
    """Aucun IRL publié à la date demandée : le bail ne peut pas citer son indice de référence."""


@dataclass(frozen=True, order=True)
class RentIndex:
    """L'IRL d'un trimestre, tel que publié au Journal officiel."""

    year: int
    quarter: int  # 1 à 4
    value: Decimal
    published: date  # parution au Journal officiel

    def __post_init__(self) -> None:
        if not 1 <= self.quarter <= 4:
            raise ValueError(f"Trimestre invalide : {self.quarter}")


def reference_index(indices: Iterable[RentIndex], on: date) -> RentIndex:
    """IRL de référence d'un bail signé le `on` : le dernier publié à cette date (art. 17-1 loi 89-462).

    Un indice paru après `on` ne compte pas, même s'il est connu au moment du calcul.
    """
    published = [index for index in indices if index.published <= on]
    if not published:
        raise NoPublishedRentIndex(f"Aucun IRL publié au {on:%d/%m/%Y}")
    return max(published, key=lambda index: (index.published, index.year, index.quarter))
