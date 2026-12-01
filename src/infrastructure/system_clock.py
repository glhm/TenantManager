"""Horloge système, à l'heure de Paris (la Lambda tourne en UTC)."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from src.application.ports import Clock

PARIS = ZoneInfo("Europe/Paris")


class ParisClock(Clock):
    def today(self) -> date:
        # Le 1er du mois à 00h30 à Paris, il est encore le mois précédent en UTC.
        return datetime.now(PARIS).date()
