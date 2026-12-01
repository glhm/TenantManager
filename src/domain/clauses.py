"""Clauses applicables à un bail et détail de règlement d'une quittance.

Règles métier : quel texte s'applique selon le type de bail, la garantie et le mois de la quittance.
Les textes eux-mêmes sont dans legal_texts.py.
"""
from __future__ import annotations

from dataclasses import dataclass

from src.domain import legal_texts as texts
from src.domain.lease import Lease, LeaseType
from src.domain.parties import PhysicalGuarantor, VisaleGuarantor
from src.domain.receipt import Receipt, ReceiptKind


def duration_label(months: int) -> str:
    """12 → « 1 an », 9 → « 9 mois »."""
    if months % 12 == 0:
        years = months // 12
        return f"{years} an" if years == 1 else f"{years} ans"
    return f"{months} mois"


@dataclass(frozen=True)
class ContractClauses:
    """Les clauses du contrat qui varient d'un bail à l'autre."""

    lease_title: str = ""  # sous-titre du contrat (« Bail Etudiant »)
    duration: str = ""  # « 1 an », « 9 mois »
    duration_paragraph: str = ""
    guarantor_designation: str = ""  # désignation de la caution parmi les parties
    guarantee_clause: str = ""  # article « Cautionnement »
    visale_annex: str = ""  # annexe « contrat de cautionnement Visale »
    guarantor_signature: str = ""

    @classmethod
    def for_lease(cls, lease: Lease) -> ContractClauses:
        student = lease.lease_type is LeaseType.STUDENT
        duration = {
            "lease_title": texts.bail_etudiant_titre if student else "",
            "duration": duration_label(lease.lease_type.duration_months),
            "duration_paragraph": texts.bail_etudiant_duree if student else texts.bail_meuble_duree,
        }
        match lease.guarantor:
            case PhysicalGuarantor():
                guarantee = {
                    "guarantor_designation": texts.la_caution_physique,
                    "guarantee_clause": texts.cautionnement_physique,
                    "guarantor_signature": texts.signature_des_garants,
                }
            case VisaleGuarantor():
                guarantee = {"guarantee_clause": texts.cautionnement_visale, "visale_annex": texts.doc_visale}
            case _:
                guarantee = {}
        return cls(**duration, **guarantee)


@dataclass(frozen=True)
class ReceiptDetail:
    """Détail du règlement imprimé sur une quittance au prorata (vide pour un mois complet)."""

    title: str = ""
    paragraph: str = ""

    @classmethod
    def for_receipt(cls, receipt: Receipt) -> ReceiptDetail:
        if receipt.kind is ReceiptKind.MOVE_IN:
            return cls(texts.titre_detail_du_reglement_quittance, texts.paragraphe_detail_du_reglement_quittance_premier_mois)
        if receipt.kind is ReceiptKind.MOVE_OUT:
            return cls(texts.titre_detail_du_reglement_quittance, texts.paragraphe_detail_du_reglement_quittance_dernier_mois)
        return cls()
