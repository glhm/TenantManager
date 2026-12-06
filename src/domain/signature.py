"""Signature électronique du bail : qui signe, qui paraphe quel document, dans quel ordre.

Règles du bailleur, indépendantes du service de signature (Zoho Sign aujourd'hui) et de la position des
champs sur les pages (détail de l'adaptateur).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Tuple

from src.domain.clauses import CautionMention
from src.domain.errors import DomainError
from src.domain.lease import Lease
from src.domain.parties import Landlord, PhysicalGuarantor

FIRST_TO_SIGN = 1
LAST_TO_SIGN = 2  # le bailleur signe après le locataire et le garant


class SignatureNotPossible(DomainError):
    """Le bail ne peut pas partir en signature (mail manquant, téléphone illisible...)."""


@dataclass(frozen=True)
class PhoneNumber:
    """Numéro de téléphone pour le code de vérification par SMS : indicatif et numéro national.

    Formats acceptés : « 06 12 34 56 78 », « +33 6 12 34 56 78 », « 0033612345678 » (France), et
    « +<indicatif> <numéro> » avec un espace après l'indicatif pour les autres pays.
    """

    country_code: str  # « +33 »
    number: str  # chiffres seuls, sans le 0 initial : « 612345678 »

    @classmethod
    def parse(cls, text: str) -> PhoneNumber:
        raw = text.strip()
        compact = re.sub(r"[\s.\-()]", "", raw)
        if compact.startswith("0033"):
            compact = "+33" + compact[4:]
        if re.fullmatch(r"0[1-9]\d{8}", compact):
            return cls("+33", compact[1:])
        if re.fullmatch(r"\+33[1-9]\d{8}", compact):
            return cls("+33", compact[3:])
        international = re.fullmatch(r"(\+\d{1,3})\s+([\d\s.\-()]{4,})", raw)
        if international and not compact.startswith("+33"):
            digits = re.sub(r"\D", "", international.group(2)).lstrip("0")
            if 4 <= len(digits) <= 14:
                return cls(international.group(1), digits)
        raise SignatureNotPossible(f"Numéro de téléphone illisible : « {text} »")


class SignerRole(Enum):
    TENANT = "locataire"
    GUARANTOR = "garant"
    LANDLORD = "bailleur"


class Verification(Enum):
    """Comment le service de signature vérifie l'identité du signataire avant qu'il signe."""

    EMAIL = "email"
    SMS = "sms"


@dataclass(frozen=True)
class Signer:
    role: SignerRole
    full_name: str
    email: str
    signing_order: int
    phone: Optional[PhoneNumber] = None
    identity_document_required: bool = False  # joint sa pièce d'identité (une fois, voir PartSigning)

    @property
    def verification(self) -> Verification:
        """Code par SMS quand un numéro est connu, sinon par mail."""
        return Verification.SMS if self.phone is not None else Verification.EMAIL


class EnvelopePart(Enum):
    """Les documents d'une enveloppe de signature."""

    LEASE = "bail"
    CAUTION_ACT = "acte de cautionnement"
    ANNEX = "annexe"  # diagnostics du bien, notice d'information : un par fichier


@dataclass(frozen=True)
class PartSigning:
    """Ce que chaque signataire fait sur un document."""

    part: EnvelopePart
    initialled_by: Tuple[SignerRole, ...]  # paraphe en bas de chaque page
    signed_by: Tuple[SignerRole, ...]  # encart complet : signature, nom, mail, date
    initials_on_last_page: bool = True  # la page de signature du bail n'a pas de paraphes
    identity_document_by: Tuple[SignerRole, ...] = ()  # pièce d'identité jointe dans l'encart de ce document
    mention: Optional[CautionMention] = None  # recopiée par les signataires de ce document avant leur signature


@dataclass(frozen=True)
class SignaturePlan:
    """Une seule enveloppe par bail : bail, acte de caution (garant physique) et annexes du bien.

    - Locataire et garant signent en même temps, le bailleur en dernier.
    - Chaque signataire paraphe chaque page du bail et de l'acte, sauf la page de signature du bail.
    - Les annexes sont paraphées par le locataire et le garant, pas par le bailleur.
    - Le garant physique signe l'acte de caution avec le même encart que le bail.
    - Locataire et garant joignent leur pièce d'identité, une seule fois : le locataire sur le bail, le
      garant sur l'acte de caution. Vérification par SMS si un numéro est connu.
    - Le garant recopie la mention de l'acte de caution, phrase par phrase, avant de le signer ; le
      service de signature refuse une phrase qui n'est pas identique.
    """

    signers: Tuple[Signer, ...]
    parts: Tuple[PartSigning, ...]

    @classmethod
    def for_lease(cls, lease: Lease, landlord: Landlord) -> SignaturePlan:
        guarantor = lease.guarantor if isinstance(lease.guarantor, PhysicalGuarantor) else None
        signers = [
            _signer(SignerRole.TENANT, lease.tenant.full_name, lease.tenant.email, lease.tenant.phone),
        ]
        if guarantor is not None:
            signers.append(_signer(SignerRole.GUARANTOR, guarantor.full_name, guarantor.email, guarantor.phone))
        if not landlord.email.strip():
            raise SignatureNotPossible("Le bailleur n'a pas d'adresse mail")
        signers.append(Signer(SignerRole.LANDLORD, landlord.full_name, landlord.email.strip(), LAST_TO_SIGN))

        everyone = tuple(s.role for s in signers)
        others = tuple(role for role in everyone if role is not SignerRole.LANDLORD)
        parts = [PartSigning(EnvelopePart.LEASE, everyone, everyone, initials_on_last_page=False,
                             identity_document_by=(SignerRole.TENANT,))]
        if lease.requires_caution_act():  # garant physique : il joint sa pièce d'identité sur l'acte
            parts.append(PartSigning(EnvelopePart.CAUTION_ACT, everyone, (SignerRole.GUARANTOR,),
                                     identity_document_by=(SignerRole.GUARANTOR,),
                                     mention=CautionMention.for_lease(lease)))
        parts.append(PartSigning(EnvelopePart.ANNEX, others, ()))
        return cls(tuple(signers), tuple(parts))

    def signer(self, role: SignerRole) -> Optional[Signer]:
        return next((s for s in self.signers if s.role is role), None)

    def part(self, part: EnvelopePart) -> Optional[PartSigning]:
        return next((p for p in self.parts if p.part is part), None)


def _signer(role: SignerRole, full_name: str, email: str, phone: str) -> Signer:
    if not email.strip():
        raise SignatureNotPossible(f"Le {role.value} {full_name} n'a pas d'adresse mail")
    return Signer(
        role=role,
        full_name=full_name,
        email=email.strip(),
        signing_order=FIRST_TO_SIGN,
        phone=PhoneNumber.parse(phone) if phone.strip() else None,
        identity_document_required=True,
    )
