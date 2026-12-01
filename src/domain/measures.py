"""Mesures du logement : surfaces et volumes."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from src.domain.errors import InvalidLease


@dataclass(frozen=True)
class Area:
    """Surface en mètres carrés (précision conservée telle que mesurée : 9,10 reste 9,10)."""

    square_meters: Decimal

    def __post_init__(self) -> None:
        if self.square_meters <= 0:
            raise InvalidLease(f"Surface invalide : {self.square_meters}")


@dataclass(frozen=True)
class Volume:
    """Volume en mètres cubes."""

    cubic_meters: Decimal

    def __post_init__(self) -> None:
        if self.cubic_meters <= 0:
            raise InvalidLease(f"Volume invalide : {self.cubic_meters}")
