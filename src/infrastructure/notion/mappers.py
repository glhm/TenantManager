"""Pages Notion → objets du domaine.

Fonctions pures : elles reçoivent des pages déjà chargées. C'est le seul endroit qui sait que le mois
d'arrivée est un texte français et le mois de départ un nombre.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Optional, Tuple

from src.application.messages import PendingRequests, SendingStatus
from src.domain.errors import DomainError
from src.domain.lease import Lease, LeaseType
from src.domain.measures import Area, Volume
from src.domain.money import Money
from src.domain.parties import Guarantor, PhysicalGuarantor, Tenant, VisaleGuarantor
from src.domain.period import Period
from src.domain.premises import Property, Room
from src.domain.rent import ChargeKind, Charges, Rent
from src.infrastructure.french import parse_date, parse_month
from src.infrastructure.notion.properties import NotionPage
from src.infrastructure.notion.schema import (
    GuaranteeOptions,
    Guarantors,
    LeaseTypeOptions,
    Properties,
    Rents,
    Rooms,
    SendingStatusOptions,
    Tenants,
)


class NotionMappingError(Exception):
    """Une page Notion ne permet pas de construire un objet du domaine valide."""


@dataclass(frozen=True)
class RelatedIds:
    """Pages liées dont un bail a besoin."""

    property: str
    room: str
    rent: str
    guarantor: Optional[str]


_SENDING_STATUSES = {
    SendingStatusOptions.READY: SendingStatus.READY,
    SendingStatusOptions.SUCCESS: SendingStatus.SUCCESS,
    SendingStatusOptions.FAILURE: SendingStatus.FAILURE,
}

_LEASE_TYPES = {
    LeaseTypeOptions.FURNISHED: LeaseType.FURNISHED,
    LeaseTypeOptions.STUDENT: LeaseType.STUDENT,
}

_CHARGES = {
    ChargeKind.SANITATION: Rents.SANITATION,
    ChargeKind.WATER: Rents.WATER,
    ChargeKind.HEATING: Rents.HEATING,
    ChargeKind.ELECTRICITY: Rents.ELECTRICITY,
    ChargeKind.INTERNET: Rents.INTERNET,
    ChargeKind.CLEANING: Rents.CLEANING,
}


def label(page: NotionPage) -> str:
    """Nom lisible d'une ligne Locataires, pour les messages d'erreur."""
    return page.text(Tenants.NAME) or page.id


def to_requests(page: NotionPage) -> PendingRequests:
    years = []
    for value in page.multi_select(Tenants.RECEIPT_YEARS):
        if value.isdigit():
            years.append(int(value))
    return PendingRequests(
        generate_lease=page.checkbox(Tenants.GENERATE_LEASE),
        generate_receipts=page.checkbox(Tenants.GENERATE_RECEIPTS),
        send_receipt=page.checkbox(Tenants.SEND_RECEIPT),
        receipt_years=tuple(sorted(years)),
        sending_status=_SENDING_STATUSES.get(page.select(Tenants.SENDING_STATUS), SendingStatus.UNSET),
        send_for_signature=page.checkbox(Tenants.SEND_FOR_SIGNATURE),
        signature_id=page.text(Tenants.SIGNATURE_ID),
    )


def related_ids(page: NotionPage) -> RelatedIds:
    def single(relation: str, what: str) -> str:
        ids = page.relation(relation)
        if not ids:
            raise NotionMappingError(f"{what} non renseigné(e)")
        return ids[0]

    guarantors = page.relation(Tenants.GUARANTORS)
    physical = page.select(Tenants.GUARANTEE) == GuaranteeOptions.PHYSICAL
    return RelatedIds(
        property=single(Tenants.PROPERTY, "bien"),
        room=single(Tenants.ROOM, "chambre"),
        rent=single(Tenants.RENT, "loyer"),
        guarantor=guarantors[0] if guarantors and physical else None,
    )


def to_lease(
    page: NotionPage,
    property_page: NotionPage,
    room_page: NotionPage,
    rent_page: NotionPage,
    guarantor_page: Optional[NotionPage] = None,
) -> Lease:
    """Construit l'agrégat ; toute incohérence devient une NotionMappingError explicite."""
    try:
        return Lease(
            id=page.id,
            tenant=Tenant(
                full_name=page.text(Tenants.NAME),
                email=page.text(Tenants.EMAIL),
                birth_date=page.text(Tenants.BIRTH_DATE),
                birth_place=page.text(Tenants.BIRTH_PLACE),
                phone=page.phone(Tenants.PHONE),
            ),
            property=to_property(property_page),
            room=to_room(room_page),
            rent=to_rent(rent_page),
            lease_type=_lease_type(page),
            occupancy=Period(*_occupancy(page)),
            guarantor=_guarantor(page, guarantor_page),
            contractual_end=_contractual_end(page),
            special_rent_clause=page.text(Tenants.SPECIAL_RENT_CLAUSE),
        )
    except (DomainError, ValueError) as error:
        raise NotionMappingError(str(error)) from error


def to_property(page: NotionPage) -> Property:
    return Property(
        id=page.id,
        address=page.text(Properties.ADDRESS),
        living_area=Area(_decimal(page, Properties.LIVING_AREA, "surface habitable du bien")),
        designation=page.text(Properties.DESIGNATION),
        housing_type=page.text(Properties.HOUSING_TYPE),
        legal_regime=page.text(Properties.LEGAL_REGIME),
        construction_date=page.text(Properties.CONSTRUCTION_DATE),
        main_rooms=page.text(Properties.MAIN_ROOMS),
        other_parts=page.text(Properties.OTHER_PARTS),
        equipment=page.text(Properties.EQUIPMENT),
        common_areas=page.text(Properties.COMMON_AREAS),
        heating=page.text(Properties.HEATING),
        hot_water=page.text(Properties.HOT_WATER),
    )


def to_room(page: NotionPage) -> Room:
    return Room(
        name=page.text(Rooms.NAME),
        area=Area(_decimal(page, Rooms.AREA, "surface de la chambre")),
        volume=Volume(_decimal(page, Rooms.VOLUME, "volume de la chambre")),
        location=page.text(Rooms.LOCATION),
    )


def to_rent(page: NotionPage) -> Rent:
    base = page.number(Rents.BASE)
    if base is None:
        raise NotionMappingError("montant du loyer non renseigné")
    charges = Charges({kind: Money.of(page.number(name) or 0) for kind, name in _CHARGES.items()})

    notion_total = page.number(Rents.CHARGES_TOTAL)
    if notion_total is not None and Money.of(notion_total) != charges.total:
        raise NotionMappingError(
            f"total des charges incohérent : Notion {Money.of(notion_total)}, somme des postes {charges.total}"
        )
    return Rent(base=Money(Decimal(str(base))), charges=charges, total_in_words=page.text(Rents.TOTAL_IN_WORDS))


def _decimal(page: NotionPage, name: str, what: str) -> Decimal:
    """Nombre saisi en texte dans Notion (« 10,07 » ou « 10.07 »), sans unité : le modèle porte l'unité."""
    raw = page.text(name)
    try:
        value = Decimal(raw.replace(",", "."))
    except InvalidOperation:
        value = None
    if value is None or not value.is_finite():
        raise NotionMappingError(f"{what} : nombre attendu sans unité, trouvé {raw!r}")
    return value


def _contractual_end(page: NotionPage) -> Optional[date]:
    raw = page.text(Tenants.CONTRACTUAL_END)
    if not raw:
        return None
    try:
        return parse_date(raw)
    except ValueError as error:
        raise NotionMappingError(f"date de fin du bail : {error}") from None


def _lease_type(page: NotionPage) -> LeaseType:
    value = page.select(Tenants.LEASE_TYPE)
    if value is None:
        raise NotionMappingError("type de bail non renseigné (Meuble ou Etudiant)")
    if value not in _LEASE_TYPES:
        raise NotionMappingError(f"type de bail inconnu : {value!r}")
    return _LEASE_TYPES[value]


def _occupancy(page: NotionPage) -> Tuple[date, Optional[date]]:
    day, month, year = (
        page.number(Tenants.ARRIVAL_DAY),
        page.text(Tenants.ARRIVAL_MONTH),
        page.number(Tenants.ARRIVAL_YEAR),
    )
    if day is None or not month or year is None:
        raise NotionMappingError("date d'arrivée incomplète (jour, mois et année requis)")
    arrival = date(int(year), parse_month(month), int(day))

    departure_parts = (
        page.number(Tenants.DEPARTURE_DAY),
        page.number(Tenants.DEPARTURE_MONTH),
        page.number(Tenants.DEPARTURE_YEAR),
    )
    if all(part is None for part in departure_parts):
        return arrival, None
    if any(part is None for part in departure_parts):
        raise NotionMappingError("date de départ incomplète (jour, mois et année requis)")
    d_day, d_month, d_year = (int(part) for part in departure_parts)
    return arrival, date(d_year, d_month, d_day)


def _guarantor(page: NotionPage, guarantor_page: Optional[NotionPage]) -> Guarantor:
    """La garantie doit être renseignée explicitement : aucune interprétation d'un champ vide."""
    guarantee = page.select(Tenants.GUARANTEE)
    if guarantee is None:
        raise NotionMappingError("garantie non renseignée (Visale ou Physique)")
    if guarantee == GuaranteeOptions.VISALE:
        return VisaleGuarantor(
            visa_number=page.text(Tenants.VISALE_NUMBER),
            contract_number=page.text(Tenants.VISALE_CONTRACT),
            issue_date=page.text(Tenants.VISALE_ISSUE_DATE),
        )
    if guarantee != GuaranteeOptions.PHYSICAL:
        raise NotionMappingError(f"garantie inconnue : {guarantee!r}")
    if guarantor_page is None:
        raise NotionMappingError("garantie physique sans fiche dans la base Garants")
    return PhysicalGuarantor(
        full_name=guarantor_page.text(Guarantors.NAME),
        address=guarantor_page.text(Guarantors.ADDRESS),
        birth_date=guarantor_page.text(Guarantors.BIRTH_DATE),
        birth_place=guarantor_page.text(Guarantors.BIRTH_PLACE),
        email=guarantor_page.email(Guarantors.EMAIL),
        phone=guarantor_page.phone(Guarantors.PHONE),
    )
