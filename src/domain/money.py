"""Montants en euros, exacts au centime."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Union

_CENT = Decimal("0.01")

Number = Union[int, float, str, Decimal]


@dataclass(frozen=True, order=True)
class Money:
    """Montant en euros, arrondi au centime (ROUND_HALF_UP) à la construction.

    Decimal plutôt que float : 0.1 + 0.2 doit faire 0.30 sur une quittance.
    """

    amount: Decimal

    def __post_init__(self) -> None:
        value = self.amount if isinstance(self.amount, Decimal) else Decimal(str(self.amount))
        object.__setattr__(self, "amount", value.quantize(_CENT, rounding=ROUND_HALF_UP))

    @classmethod
    def of(cls, value: Number) -> Money:
        return cls(Decimal(str(value)))

    @classmethod
    def zero(cls) -> Money:
        return cls(Decimal(0))

    def __add__(self, other: Money) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        return Money(self.amount + other.amount)

    def __radd__(self, other: object) -> Money:
        # Permet sum(montants), qui commence par 0.
        if other == 0:
            return self
        return NotImplemented

    def __mul__(self, factor: Union[int, Fraction]) -> Money:
        """Multiplie par un entier ou une fraction exacte, puis arrondit au centime."""
        if isinstance(factor, int):
            return Money(self.amount * factor)
        if isinstance(factor, Fraction):
            return Money(self.amount * factor.numerator / factor.denominator)
        return NotImplemented

    __rmul__ = __mul__

    def __str__(self) -> str:
        return f"{self.amount:.2f}"
