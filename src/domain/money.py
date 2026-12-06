"""Montants en euros, exacts au centime."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Union

from num2words import num2words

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

    def in_words(self) -> str:
        """1048,50 → « mille quarante-huit euros et cinquante centimes ».

        Mention « en toutes lettres » du bail et de l'acte de caution : en cas d'écart avec les chiffres,
        c'est elle qui fait foi (art. 2297 C. civ.). Le mode « currency » de num2words n'est pas utilisé :
        il lit un entier comme des centimes et écrit « et zéro centimes ».
        """
        euros, cents = divmod(int(self.amount * 100), 100)
        words = num2words(euros, lang="fr")
        if euros >= 2 and words.endswith(("million", "millions", "milliard", "milliards")):
            text = f"{words} d'euros"
        else:
            text = f"{words} {'euros' if euros >= 2 else 'euro'}"
        if cents:
            text += f" et {num2words(cents, lang='fr')} {'centimes' if cents >= 2 else 'centime'}"
        return text

    def whole_euros(self) -> Money:
        """Arrondi à l'euro inférieur : 39216,92 → 39216,00."""
        return Money(self.amount.to_integral_value(rounding=ROUND_FLOOR))

    def in_whole_figures(self) -> str:
        """39216 → « 39216 » : montant sans centimes, sans séparateur de milliers."""
        if self.amount != self.amount.to_integral_value():
            raise ValueError(f"{self} n'est pas un nombre entier d'euros")
        return str(int(self.amount))

    def in_figures(self) -> str:
        """1048,5 → « 1048,50 » : virgule décimale, sans séparateur de milliers."""
        return f"{self.amount:.2f}".replace(".", ",")

    def __str__(self) -> str:
        return f"{self.amount:.2f}"
