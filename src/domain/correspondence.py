"""Correspondance avec le locataire : le texte que le bailleur envoie avec un document.

Contenu décidé par le bailleur, indépendant du moyen d'envoi (Gmail aujourd'hui).
"""
from __future__ import annotations

from dataclasses import dataclass

from src.domain.lease import Lease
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


def signature_invitation(lease: Lease, landlord_name: str) -> CoverLetter:
    """Titre de l'enveloppe de signature et mot joint à l'invitation envoyée aux signataires."""
    act = " et l'acte de cautionnement" if lease.requires_caution_act() else ""
    return CoverLetter(
        subject=f"Bail de location - {lease.tenant.full_name}",
        body=(
            f"Bonjour,\n\nVoici le bail de location{act} du logement situé {lease.property.address}, avec ses "
            "annexes, à signer en ligne. Chaque page est à parapher ; une pièce d'identité est demandée au moment "
            f"de la signature. Je signe en dernier.\n\nBien à vous,\n{landlord_name}"
        ),
    )
