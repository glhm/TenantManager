"""Objets du domaine → placeholders des modèles Google Docs.

Le contrat avec les modèles est TEMPLATE_PLACEHOLDERS, relevé sur les 4 modèles réels. Les clauses
viennent du domaine (domain/clauses.py) ; ce module ne fait que traduire et formater. Certaines clauses
contiennent des emplacements {{NOM}} : ils sont développés ici, en Python, pour que le résultat ne
dépende pas de l'ordre des remplacements.
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Dict, FrozenSet, Optional

from src.application.messages import Document, DocumentKind
from src.domain.clauses import CautionMention, ContractClauses, ReceiptDetail
from src.domain.lease import Lease
from src.domain.money import Money
from src.domain.parties import Guarantor, PhysicalGuarantor
from src.domain.receipt import Receipt, ReceiptKind
from src.domain.rent import ChargeKind
from src.domain.rent_index import RentIndex
from src.infrastructure.french import format_date, month_name, quarter_name

Placeholders = Dict[str, str]

TEMPLATE_PLACEHOLDERS: Dict[DocumentKind, FrozenSet[str]] = {
    DocumentKind.LEASE: frozenset({
        "TYPE_BAIL_MEUBLE", "LA_CAUTION", "NOM_LOCATAIRE", "LIEU_NAISSANCE_LOCATAIRE", "DATE_NAISSANCE_LOCATAIRE",
        "DESIGNATION_BIEN", "ADRESSE_LOGEMENT", "TYPE_HABITAT", "REGIME_JURIDIQUE", "DATE_CONSTRUCTION",
        "SURFACE_HABITABLE", "NOMBRE_PIECES", "AUTRES_PARTIES_LOGEMENT", "ELEMENTS_EQUIPEMENT_LOGEMENT",
        "MODALITE_CHAUFFAGE", "MODALITE_EAU", "LOCALISATION", "SURFACE_CHAMBRE", "VOLUME_HABITABLE",
        "ENUMERATION_COMMUNS", "DATE_CONTRAT", "DATE_FIN", "PARAGRAPHE_DUREE_CONTRAT", "MONTANT_LOYER",
        "ASSAINISSEMENT", "EAU", "CHAUFFAGE", "ELEC", "WIFI", "MENAGE", "MONTANT_CHARGES", "MONTANT_TOTAL",
        "MONTANT_TOTAL_LETTRES", "PRORATA_TOTAL_CC", "TOTAL_1ER_MOIS", "MENTION_SPECIALE_LOYER",
        "MONTANT_GARANTIES", "CAUTIONNEMENT", "DOC_VISA", "SIGN_GARANT", "NOM_GARANT",
        "IRL_TRIMESTRE", "IRL_DATE_JO", "IRL_VALEUR",
    }),
    DocumentKind.CAUTION_ACT: frozenset({
        "NOM_GARANT", "DATE_NAISSANCE_GARANT", "LIEU_NAISSANCE_GARANT", "ADRESSE_GARANT", "NOM_LOCATAIRE",
        "ADRESSE_LOGEMENT", "DUREE_CONTRAT", "DATE_CONTRAT", "MONTANT_LOYER", "MONTANT_CHARGES", "MONTANT_TOTAL",
        "MONTANT_TOTAL_LETTRES", "MONTANT_MAX_CAUTION", "MONTANT_MAX_CAUTION_LETTRES", "MENTION_CAUTION",
        "IRL_TRIMESTRE", "IRL_DATE_JO", "IRL_VALEUR",
    }),
    DocumentKind.DEPOSIT_CERTIFICATE: frozenset({
        "NOM_LOCATAIRE", "ADRESSE_LOGEMENT", "ANNEE_ARRIVEE", "MONTANT_GARANTIES",
    }),
    DocumentKind.RECEIPT: frozenset({
        "MOIS_COURANT", "ANNEE_COURANTE", "NOM_LOCATAIRE", "ADRESSE_LOGEMENT", "SOMME_DUE",
        "JOUR_DEBUT_QUITTANCE", "NOMBRE_JOUR_MOIS", "MONTANT_LOYER", "MONTANT_CHARGES",
        "TITRE_DETAIL_DU_REGLEMENT", "PARAGRAPHE_DETAIL_REGLEMENT_QUITTANCES",
    }),
}

_CHARGE_KEYS = {
    ChargeKind.SANITATION: "ASSAINISSEMENT",
    ChargeKind.WATER: "EAU",
    ChargeKind.HEATING: "CHAUFFAGE",
    ChargeKind.ELECTRICITY: "ELEC",
    ChargeKind.INTERNET: "WIFI",
    ChargeKind.CLEANING: "MENAGE",
}

_NESTED = re.compile(r"\{\{([A-Z0-9_]+)\}\}")


def decimal_fr(value: Decimal) -> str:
    """Virgule décimale, pas de séparateur de milliers : 1048,5 ; la précision saisie est conservée."""
    return format(value, "f").replace(".", ",")


def amount(value: Money) -> str:
    """Montant au centime : « 1048,50 ». L'unité (€, euros) est écrite dans le modèle."""
    return value.in_figures()


def mention_lines(mention: Optional[CautionMention]) -> str:
    """Mention de la caution : les lignes numérotées, une par paragraphe, entre un guillemet ouvrant (ligne 1)
    et un guillemet fermant (dernière ligne). Toujours le même nombre de lignes (longueur bornée par le
    domaine), donc les champs de saisie et la signature qui suivent restent à la même hauteur."""
    if mention is None:
        return ""
    last = len(mention.lines)
    return "\n".join(f"{number}. {'« ' if number == 1 else ''}{line}{' »' if number == last else ''}"
                     for number, line in enumerate(mention.lines, start=1))


def build_placeholders(document: Document) -> Placeholders:
    lease = document.lease
    values: Placeholders = {}
    values.update(_parties_and_premises(lease))
    values.update(_money(lease))
    values.update(_contract(lease))
    values.update(_guarantor(lease.guarantor))
    if document.receipt is not None:
        values.update(_receipt(lease, document.receipt))
    if "IRL_VALEUR" in TEMPLATE_PLACEHOLDERS[document.kind]:
        if document.rent_index is None:
            raise ValueError(f"{document.kind.value} sans IRL de référence : rien n'est généré")
        values.update(_rent_index(document.rent_index))
    return _expand(values)


def _rent_index(index: RentIndex) -> Placeholders:
    """IRL de référence cité par la clause de révision du bail et de l'acte de caution."""
    return {
        "IRL_TRIMESTRE": quarter_name(index.quarter, index.year),
        "IRL_DATE_JO": format_date(index.published),
        "IRL_VALEUR": decimal_fr(index.value),
    }


def _parties_and_premises(lease: Lease) -> Placeholders:
    tenant, prop, room = lease.tenant, lease.property, lease.room
    return {
        "NOM_LOCATAIRE": tenant.full_name,
        "DATE_NAISSANCE_LOCATAIRE": tenant.birth_date,
        "LIEU_NAISSANCE_LOCATAIRE": tenant.birth_place,
        "ADRESSE_LOGEMENT": prop.address,
        "DESIGNATION_BIEN": prop.designation,
        "TYPE_HABITAT": prop.housing_type,
        "REGIME_JURIDIQUE": prop.legal_regime,
        "DATE_CONSTRUCTION": prop.construction_date,
        "SURFACE_HABITABLE": decimal_fr(prop.living_area.square_meters),
        "NOMBRE_PIECES": prop.main_rooms,
        "AUTRES_PARTIES_LOGEMENT": prop.other_parts,
        "ELEMENTS_EQUIPEMENT_LOGEMENT": prop.equipment,
        "ENUMERATION_COMMUNS": prop.common_areas,
        "MODALITE_CHAUFFAGE": prop.heating,
        "MODALITE_EAU": prop.hot_water,
        "LOCALISATION": room.location,
        "SURFACE_CHAMBRE": decimal_fr(room.area.square_meters),
        "VOLUME_HABITABLE": decimal_fr(room.volume.cubic_meters),
    }


def _money(lease: Lease) -> Placeholders:
    rent, first = lease.rent, lease.first_month_share
    values = {key: amount(rent.charges.amount(kind)) for kind, key in _CHARGE_KEYS.items()}
    values.update({
        "MONTANT_LOYER": amount(rent.base),
        "MONTANT_CHARGES": amount(rent.charges.total),
        "MONTANT_TOTAL": amount(rent.total),
        "MONTANT_TOTAL_LETTRES": rent.total.in_words(),
        "MONTANT_MAX_CAUTION": lease.caution_cap.in_whole_figures(),
        "MONTANT_MAX_CAUTION_LETTRES": lease.caution_cap.in_words(),
        "MONTANT_GARANTIES": amount(lease.security_deposit),
        "NOMBRE_JOURS_PREMIER_MOIS": str(lease.first_month_days),
        "PRORATA_TOTAL_CC": amount(first.total),
        "PRORATA_LOYER": amount(first.rent),
        "PRORATA_CHARGES": amount(first.charges),
        "TOTAL_1ER_MOIS": amount(lease.amount_due_at_signing),
        "MENTION_SPECIALE_LOYER": lease.special_rent_clause,
    })
    return values


def _contract(lease: Lease) -> Placeholders:
    start, clauses = lease.occupancy.start, ContractClauses.for_lease(lease)
    return {
        "DATE_CONTRAT": format_date(start),
        "JOUR_ARRIVEE": str(start.day),
        "ANNEE_ARRIVEE": str(start.year),
        "DATE_FIN": format_date(lease.contractual_end) if lease.contractual_end else "",
        "DUREE_CONTRAT": clauses.duration,
        "TYPE_BAIL_MEUBLE": clauses.lease_title,
        "PARAGRAPHE_DUREE_CONTRAT": clauses.duration_paragraph,
        "LA_CAUTION": clauses.guarantor_designation,
        "CAUTIONNEMENT": clauses.guarantee_clause,
        "DOC_VISA": clauses.visale_annex,
        "SIGN_GARANT": clauses.guarantor_signature,
        "MENTION_CAUTION": mention_lines(CautionMention.for_lease(lease)),
    }


def _guarantor(guarantor: Optional[Guarantor]) -> Placeholders:
    """Valeurs des emplacements {{..._GARANT}} utilisés par les clauses, la page de signature du bail
    (vide sans garant physique) et l'acte de caution."""
    if not isinstance(guarantor, PhysicalGuarantor):
        return {"NOM_GARANT": ""}
    return {
        "NOM_GARANT": guarantor.full_name,
        "ADRESSE_GARANT": guarantor.address,
        "DATE_NAISSANCE_GARANT": guarantor.birth_date,
        "LIEU_NAISSANCE_GARANT": guarantor.birth_place,
    }


def _receipt(lease: Lease, receipt: Receipt) -> Placeholders:
    detail = ReceiptDetail.for_receipt(receipt)
    values = {
        "MOIS_COURANT": month_name(receipt.month.month),
        "ANNEE_COURANTE": str(receipt.month.year),
        "JOUR_EMISSION_QUITTANCE": str(receipt.issue_date.day),
        "SOMME_DUE": amount(receipt.share.total),
        "JOUR_DEBUT_QUITTANCE": str(receipt.first_day),
        "JOUR_FIN_QUITTANCE": str(receipt.last_day),
        "NOMBRE_JOUR_MOIS": str(receipt.month.days),
        "TITRE_DETAIL_DU_REGLEMENT": detail.title,
        "PARAGRAPHE_DETAIL_REGLEMENT_QUITTANCES": detail.paragraph,
    }
    # Emplacements utilisés par les paragraphes de détail : la part réellement due ce mois-ci.
    if receipt.kind is ReceiptKind.MOVE_IN:
        values.update({
            "NOMBRE_JOURS_PREMIER_MOIS": str(receipt.occupied_days),
            "PRORATA_TOTAL_CC": amount(receipt.share.total),
            "PRORATA_LOYER": amount(receipt.share.rent),
            "PRORATA_CHARGES": amount(receipt.share.charges),
        })
    elif receipt.kind is ReceiptKind.MOVE_OUT:
        values.update({
            "JOUR_DEPART": str(receipt.last_day),
            "PRORATA_TOTAL_CC_DEPART": amount(receipt.share.total),
            "PRORATA_LOYER_DEPART": amount(receipt.share.rent),
            "PRORATA_CHARGES_DEPART": amount(receipt.share.charges),
        })
    return values


def _expand(values: Placeholders) -> Placeholders:
    """Remplace les placeholders contenus dans les valeurs elles-mêmes (un niveau d'imbrication suffit)."""
    return {key: _NESTED.sub(lambda m: values.get(m.group(1), m.group(0)), value) for key, value in values.items()}
