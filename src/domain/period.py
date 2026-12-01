"""Mois civils et périodes d'occupation."""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from typing import Iterator, Optional, Tuple

from src.domain.errors import InvalidLease


@dataclass(frozen=True, order=True)
class Month:
    """Un mois civil (année + numéro de mois)."""

    year: int
    month: int

    def __post_init__(self) -> None:
        if not 1 <= self.month <= 12:
            raise ValueError(f"Mois invalide : {self.month}")

    @classmethod
    def of(cls, day: date) -> Month:
        return cls(day.year, day.month)

    @classmethod
    def all_of(cls, year: int) -> Iterator[Month]:
        return (cls(year, m) for m in range(1, 13))

    @property
    def days(self) -> int:
        """Nombre de jours réel (29 en février les années bissextiles)."""
        return calendar.monthrange(self.year, self.month)[1]

    @property
    def first_day(self) -> date:
        return date(self.year, self.month, 1)

    @property
    def last_day(self) -> date:
        return date(self.year, self.month, self.days)


@dataclass(frozen=True)
class Period:
    """Période d'occupation : du jour d'arrivée au jour de départ, tous deux occupés.

    Le départ est optionnel (bail en cours).
    """

    start: date
    end: Optional[date] = None

    def __post_init__(self) -> None:
        if self.end is not None and self.end < self.start:
            raise InvalidLease(f"Départ ({self.end}) antérieur à l'arrivée ({self.start})")

    def overlap(self, month: Month) -> Optional[Tuple[date, date]]:
        """Premier et dernier jour occupés dans le mois, ou None si le mois n'est pas occupé."""
        first = max(self.start, month.first_day)
        last = month.last_day if self.end is None else min(self.end, month.last_day)
        return (first, last) if first <= last else None

    def ends_in(self, month: Month) -> bool:
        return self.end is not None and Month.of(self.end) == month

    def starts_in(self, month: Month) -> bool:
        return Month.of(self.start) == month

    def is_over_before(self, month: Month) -> bool:
        """Vrai si le départ a eu lieu avant le premier jour du mois."""
        return self.end is not None and self.end < month.first_day
