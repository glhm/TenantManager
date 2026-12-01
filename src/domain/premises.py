"""Le logement loué : le bien et la chambre."""
from __future__ import annotations

from dataclasses import dataclass

from src.domain.errors import InvalidLease
from src.domain.measures import Area, Volume


@dataclass(frozen=True)
class Property:
    """Le bien (le logement en colocation), avec sa désignation légale.

    Les champs descriptifs sont du texte recopié dans le bail (« Immeuble collectif », « 1963 »...).
    """

    id: str
    address: str
    living_area: Area
    designation: str = ""
    housing_type: str = ""
    legal_regime: str = ""
    construction_date: str = ""
    main_rooms: str = ""
    other_parts: str = ""
    equipment: str = ""
    common_areas: str = ""
    heating: str = ""
    hot_water: str = ""

    def __post_init__(self) -> None:
        if not self.id:
            raise InvalidLease("Le bien doit avoir un identifiant")
        if not self.address.strip():
            raise InvalidLease("Le bien doit avoir une adresse")


@dataclass(frozen=True)
class Room:
    """La chambre louée à titre privatif dans le bien."""

    name: str
    area: Area
    volume: Volume
    location: str = ""

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise InvalidLease("La chambre doit avoir un nom")
