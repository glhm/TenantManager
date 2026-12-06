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
    """Titre de l'enveloppe de signature et mot joint à l'invitation, le même pour tous les signataires :
    il dit ce que chacun doit faire."""
    with_act = lease.requires_caution_act()
    lease_text = f"le bail de location du logement situé {lease.property.address}"
    documents = f"{lease_text}, l'acte de cautionnement et leurs annexes" if with_act else f"{lease_text} et ses annexes"
    steps = [
        f"{lease.tenant.full_name}, locataire : paraphez chaque page, joignez votre pièce d'identité (carte "
        "d'identité ou passeport, recto verso), puis signez le bail."
    ]
    if with_act:
        steps.append(
            f"{lease.guarantor.full_name}, garant : paraphez chaque page, puis, dans l'acte de cautionnement, "
            "recopiez au clavier chaque phrase numérotée de la mention dans le champ du même numéro, à "
            "l'identique. Joignez votre pièce d'identité (recto verso), puis signez le bail et l'acte."
        )
    steps.append("Moi, bailleur : je signe en dernier, une fois vos signatures reçues.")
    return CoverLetter(
        subject=f"Bail de location - {lease.tenant.full_name}",
        body=(
            f"Bonjour,\n\nVoici, à signer en ligne, {documents}. Un code de vérification vous sera envoyé "
            "pour ouvrir les documents.\n\n"
            "Ce que chacun doit faire :\n\n" + "\n\n".join(f"- {step}" for step in steps)
            + f"\n\nBien à vous,\n{landlord_name}"
        ),
    )
