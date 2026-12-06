"""Français des documents : noms de mois, dates et montants en toutes lettres."""
from __future__ import annotations

import re
import unicodedata
from datetime import date

from num2words import num2words

from src.domain.money import Money

MONTH_NAMES = (
    "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
    "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre",
)


def month_name(month: int) -> str:
    """1 → « Janvier »."""
    return MONTH_NAMES[month - 1]


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.strip().lower())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


_BY_NORMALIZED_NAME = {_normalize(name): index for index, name in enumerate(MONTH_NAMES, start=1)}


def parse_month(name: str) -> int:
    """« Février », « fevrier », « FÉVRIER » → 2. Lève ValueError si le nom est inconnu."""
    try:
        return _BY_NORMALIZED_NAME[_normalize(name)]
    except KeyError:
        raise ValueError(f"Mois inconnu : {name!r}") from None


_TEXT_DATE = re.compile(r"^(\d{1,2})(?:er)?\s+(\S+)\s+(\d{4})$", re.IGNORECASE)
_NUMERIC_DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def parse_date(text: str) -> date:
    """« 28 février 2026 », « 1er Mars 2026 », « 28/02/2026 » → date. Lève ValueError sinon."""
    cleaned = " ".join(text.split())
    if match := _TEXT_DATE.match(cleaned):
        day, month, year = int(match[1]), parse_month(match[2]), int(match[3])
    elif match := _NUMERIC_DATE.match(cleaned):
        day, month, year = int(match[1]), int(match[2]), int(match[3])
    else:
        raise ValueError(f"Date illisible : {text!r}")
    try:
        return date(year, month, day)
    except ValueError:
        raise ValueError(f"Date inexistante : {text!r}") from None


def format_date(day: date) -> str:
    """date(2026, 2, 28) → « 28 Février 2026 » (même format pour toutes les dates des documents)."""
    return f"{day.day} {month_name(day.month)} {day.year}"


def amount_in_words(value: Money) -> str:
    """1048,50 → « mille quarante-huit euros et cinquante centimes » (mention « en toutes lettres »).

    Le mode « currency » de num2words n'est pas utilisé : il lit un entier comme des centimes et écrit
    « et zéro centimes ». Les centimes ne sont écrits que s'il y en a.
    """
    euros, cents = divmod(int(value.amount * 100), 100)
    words = num2words(euros, lang="fr")
    if euros >= 2 and words.endswith(("million", "millions", "milliard", "milliards")):
        text = f"{words} d'euros"
    else:
        text = f"{words} {'euros' if euros >= 2 else 'euro'}"
    if cents:
        text += f" et {num2words(cents, lang='fr')} {'centimes' if cents >= 2 else 'centime'}"
    return text
