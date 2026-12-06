"""Pages au format de l'API publique Notion, avec les vrais noms de propriétés et des données fictives."""
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional


def title(text: str) -> Dict[str, Any]:
    return {"type": "title", "title": [{"plain_text": text}] if text else []}


def text(value: str, *more_segments: str) -> Dict[str, Any]:
    segments = [value, *more_segments] if value else []
    return {"type": "rich_text", "rich_text": [{"plain_text": s} for s in segments]}


def number(value: Optional[float]) -> Dict[str, Any]:
    return {"type": "number", "number": value}


def select(name: Optional[str]) -> Dict[str, Any]:
    return {"type": "select", "select": {"name": name} if name else None}


def multi_select(names: Iterable[str]) -> Dict[str, Any]:
    return {"type": "multi_select", "multi_select": [{"name": n} for n in names]}


def checkbox(value: bool) -> Dict[str, Any]:
    return {"type": "checkbox", "checkbox": value}


def phone(value: Optional[str]) -> Dict[str, Any]:
    return {"type": "phone_number", "phone_number": value}


def relation(*ids: str) -> Dict[str, Any]:
    return {"type": "relation", "relation": [{"id": i} for i in ids], "has_more": False}


def formula_number(value: float) -> Dict[str, Any]:
    return {"type": "formula", "formula": {"type": "number", "number": value}}


def page(page_id: str, **properties: Dict[str, Any]) -> Dict[str, Any]:
    return {"object": "page", "id": page_id, "properties": properties}


def tenant_page(page_id: str = "tenant-1", **overrides: Dict[str, Any]) -> Dict[str, Any]:
    props = {
        "{NOM_LOCATAIRE}": title("Jeanne Dupont"),
        "Mail": text("jeanne@example.com"),
        "{DATE_NAISSANCE_LOCATAIRE}": text("2 mars 2003"),
        "{LIEU_NAISSANCE_LOCATAIRE}": text("Brest"),
        "{JOUR_ARRIVEE}": number(10),
        "{MOIS_ARRIVEE}": text("Septembre"),
        "{ANNEE_ARRIVEE}": number(2025),
        "{JOUR_DEPART}": number(None),
        "{MOIS_DEPART}": number(None),
        "{ANNEE_DEPART}": number(None),
        "{DATE_FIN}": text("9 septembre 2026"),
        "MENTION_SPECIALE_LOYER": text(""),
        "TypeDeBail": select("Meuble"),
        "Garantie": select("Physique"),
        "{N_VISALE}": text(""),
        "{N_CONTRAT_VISALE}": text(""),
        "{DATE_EMISSION_VISALE}": text(""),
        "🏠 Biens": relation("property-1"),
        "🛏️ Chambres": relation("room-1"),
        "💲 Loyers": relation("rent-1"),
        "🪙 Garants": relation("guarantor-1"),
        "ActiverGeneration": checkbox(True),
        "ActiverGenerationQuittances": checkbox(False),
        "ANNEES": multi_select(["2026", "2025"]),
        "EnvoyerQuittance": checkbox(False),
        "EnvoiQuittanceResult": select(None),
        "Téléphone": phone(None),
        "EnvoyerSignature": checkbox(False),
        "SignatureStatut": select(None),
        "SignatureId": text(""),
    }
    props.update(overrides)
    return page(page_id, **props)


def property_page(page_id: str = "property-1") -> Dict[str, Any]:
    return page(
        page_id,
        **{
            "{ADRESSE_LOGEMENT}": title("8 rue Exemple, 75011 Paris"),
            "{DESIGNATION_BIEN}": text("Appartement T5 au 2e étage"),
            "{TYPE_HABITAT}": text("Immeuble collectif"),
            "{REGIME_JURIDIQUE}": text("Copropriété"),
            "{DATE_CONSTRUCTION}": text("Avant 1949"),
            "{SURFACE_HABITABLE}": text("81,83"),
            "{NOMBRE_PIECES}": text("5"),
            "{AUTRES_PARTIES_LOGEMENT}": text("Cave"),
            "{ELEMENTS_EQUIPEMENT_LOGEMENT}": text("Cuisine équipée"),
            "{ENUMERATION_COMMUNS}": text("Cuisine, salon, salle de bain"),
            "{MODALITE_CHAUFFAGE}": text("Collectif"),
            "{MODALITE_EAU}": text("Individuelle"),
        },
    )


def room_page(page_id: str = "room-1", **overrides: Dict[str, Any]) -> Dict[str, Any]:
    return page(
        page_id,
        **{
            "Nom": title("Chambre 2"),
            "{LOCALISATION}": text("au premier étage"),
            "{SURFACE_CHAMBRE}": text("10,07"),
            "{VOLUME_HABITABLE}": text("27.27"),
            **overrides,
        },
    )


def rent_page(page_id: str = "rent-1", charges_total: float = 88.5) -> Dict[str, Any]:
    return page(
        page_id,
        **{
            "Loyer": title("408.5"),
            "{MONTANT_LOYER}": number(320),
            "{ASSAINISSEMENT}": number(2),
            "{EAU}": number(5),
            "{CHAUFFAGE}": number(0),
            "{ELEC}": number(67),
            "{WIFI}": number(6),
            "{MENAGE}": number(8.5),
            "{MONTANT_CHARGES}": formula_number(charges_total),
            "{MONTANT_TOTAL_LETTRES}": text("Quatre cent huit euros et cinquante centimes"),
        },
    )


def guarantor_page(page_id: str = "guarantor-1") -> Dict[str, Any]:
    return page(
        page_id,
        **{
            "{NOM_GARANT}": title("Paul Martin"),
            "{ADRESSE_GARANT}": text("3 rue des Lilas, 35000 Rennes"),
            "{DATE_NAISSANCE_GARANT}": text("1 janvier 1970"),
            "{LIEU_NAISSANCE_GARANT}": text("Nantes"),
            "E-mail": {"type": "email", "email": "paul@example.com"},
            "Téléphone": {"type": "phone_number", "phone_number": "0600000000"},
        },
    )
