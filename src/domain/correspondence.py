"""Correspondance avec le locataire : le texte que le bailleur envoie avec un document.

Contenu décidé par le bailleur, indépendant du moyen d'envoi (Gmail aujourd'hui).
"""
from __future__ import annotations

from dataclasses import dataclass

from src.domain.parties import Tenant
from src.domain.period import Month


@dataclass(frozen=True)
class CoverLetter:
    """Objet et corps du message qui accompagne un document."""

    subject: str
    body: str


def receipt_cover_letter(tenant: Tenant, month: Month, landlord_name: str) -> CoverLetter:
    return CoverLetter(
        subject=f"Quittance de loyer {month.month:02d} {month.year} {tenant.full_name}",
        body=f"Veuillez trouver ci-joint votre quittance de loyer.\n\nBien à vous,\n{landlord_name}",
    )
