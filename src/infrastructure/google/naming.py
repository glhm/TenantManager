"""Noms des fichiers dans Drive.

Convention inchangée par rapport à l'ancienne version, pour retrouver les quittances déjà rangées :
Quittance--<Nom_Locataire>--<date d'émission AAAAMMJJ>--<loyer>--<charges>, avec « v » à la place du point.
"""
from __future__ import annotations

import re

from src.application.messages import Document, DocumentKind
from src.domain.lease import Lease
from src.domain.money import Money
from src.domain.period import Month


def file_label(full_name: str) -> str:
    """« Marie, Claire DURAND » → « Marie_Claire_DURAND » (nom fictif)."""
    return full_name.replace(" ", "_").replace("'", "_").replace(",", "")


def _amount(value: Money) -> str:
    return str(value).replace(".", "v")


def document_name(document: Document) -> str:
    label = file_label(document.lease.tenant.full_name)
    if document.kind is DocumentKind.LEASE:
        return f"Bail_location_{label}"
    if document.kind is DocumentKind.CAUTION_ACT:
        return f"Acte_de_caution_solidaire_{label}"
    if document.kind is DocumentKind.DEPOSIT_CERTIFICATE:
        return f"Attestation_reception_depot_garantie_{label}"
    receipt = document.receipt
    return (
        f"Quittance--{label}--{receipt.issue_date:%Y%m%d}"
        f"--{_amount(receipt.share.rent)}--{_amount(receipt.share.charges)}"
    )


def receipt_pattern(lease: Lease, month: Month) -> re.Pattern:
    """Toutes les quittances d'un bail pour un mois, quel que soit le jour d'émission ou le montant."""
    label = re.escape(file_label(lease.tenant.full_name))
    return re.compile(rf"^Quittance--{label}--{month.year}{month.month:02d}(0[0-9]|[12][0-9]|3[01])--.*$")
