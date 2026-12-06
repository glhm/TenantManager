"""Clauses applicables à un bail et détail de règlement d'une quittance.

Règles métier : quel texte s'applique selon le type de bail, la garantie et le mois de la quittance.
Les textes eux-mêmes sont dans legal_texts.py.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from src.domain import legal_texts as texts
from src.domain.errors import InvalidLease
from src.domain.lease import CAUTION_YEARS, Lease, LeaseType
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
class CautionMention:
    """Mention que le garant recopie lui-même, phrase par phrase, avant de signer l'acte de caution.

    Sans elle, l'acte est nul (art. 2297 C. civ.). Une mention tapée dans un champ de signature électronique
    vaut mention manuscrite (art. 1174 C. civ.). L'acte imprime les phrases numérotées, une par ligne ; le
    garant recopie chacune dans son champ, qui refuse un texte différent.
    """

    SENTENCES = len(texts.mention_caution)  # place réservée dans l'acte : un champ par phrase
    MAX_CHARS = 100  # une phrase tient sur une ligne de l'acte (9 pt) et dans son champ de saisie (9 pt)

    sentences: Tuple[str, ...]

    def __post_init__(self) -> None:
        if len(self.sentences) != self.SENTENCES:
            raise InvalidLease(f"Mention de caution en {len(self.sentences)} phrases au lieu de {self.SENTENCES}")
        too_long = [s for s in self.sentences if len(s) > self.MAX_CHARS]
        if too_long:
            raise InvalidLease(f"Phrase de la mention de caution trop longue pour l'acte ({len(too_long[0])} "
                               f"caractères, {self.MAX_CHARS} au plus) : {too_long[0]}")

    @classmethod
    def for_lease(cls, lease: Lease) -> Optional[CautionMention]:
        """Mention de l'acte de caution, ou None si le bail n'a pas d'acte (pas de garant physique)."""
        if not lease.requires_caution_act():
            return None
        cap = lease.caution_cap
        values = {
            "locataire": lease.tenant.full_name,
            "plafond_chiffres": cap.in_whole_figures(),
            "plafond_lettres": cap.in_words(),
            "duree": duration_label(12 * CAUTION_YEARS),
        }
        return cls(tuple(sentence.format(**values) for sentence in texts.mention_caution))

    @property
    def text(self) -> str:
        return " ".join(self.sentences)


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
