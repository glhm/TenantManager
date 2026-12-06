"""Entrées et sorties des use cases : demandes en attente, documents, mails."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Tuple

from src.domain.lease import Lease
from src.domain.receipt import Receipt
from src.domain.rent_index import RentIndex
from src.domain.signature import EnvelopePart, SignaturePlan


class SendingStatus(Enum):
    """État de l'envoi de la quittance du mois (piloté depuis Notion)."""

    UNSET = "unset"
    READY = "ready"  # « Reinit » : prêt à envoyer
    SUCCESS = "success"
    FAILURE = "failure"


class SignatureStatus(Enum):
    """État de l'envoi du bail en signature électronique."""

    SENT = "sent"
    FAILED = "failed"
    SIGNED = "signed"  # plus tard : PDF signé récupéré


@dataclass(frozen=True)
class PendingRequests:
    """Ce que l'utilisateur a demandé pour un bail (cases à cocher)."""

    generate_lease: bool = False
    generate_receipts: bool = False
    send_receipt: bool = False
    receipt_years: Tuple[int, ...] = ()
    sending_status: SendingStatus = SendingStatus.UNSET
    send_for_signature: bool = False
    signature_id: str = ""  # enveloppe déjà envoyée : rempli = pas de second envoi

    @property
    def wants_receipt_sent(self) -> bool:
        return self.send_receipt and self.sending_status is SendingStatus.READY


@dataclass(frozen=True)
class PendingLease:
    lease: Lease
    requests: PendingRequests


@dataclass(frozen=True)
class RejectedLease:
    """Ligne de la source de données qui ne forme pas un bail valide (champ manquant, incohérence)."""

    lease_id: str
    label: str
    reason: str
    requests: Optional[PendingRequests] = None


@dataclass(frozen=True)
class LoadedLeases:
    pending: List[PendingLease] = field(default_factory=list)
    rejected: List[RejectedLease] = field(default_factory=list)


class DocumentKind(Enum):
    LEASE = "bail"
    CAUTION_ACT = "acte de cautionnement"
    DEPOSIT_CERTIFICATE = "attestation de dépôt de garantie"
    RECEIPT = "quittance"


@dataclass(frozen=True)
class Document:
    """Un document à produire pour un bail. Une quittance porte en plus le mois concerné ; le bail et
    l'acte de caution, l'IRL de référence qu'ils citent (absent quand on ne fait que chercher le document)."""

    kind: DocumentKind
    lease: Lease
    receipt: Optional[Receipt] = None
    rent_index: Optional[RentIndex] = None

    def __post_init__(self) -> None:
        if (self.kind is DocumentKind.RECEIPT) != (self.receipt is not None):
            raise ValueError("Une quittance (et seulement elle) doit porter un Receipt")


@dataclass(frozen=True)
class StoredFile:
    id: str
    name: str


@dataclass(frozen=True)
class Attachment:
    filename: str
    content: bytes
    mime_type: str = "application/pdf"

    @classmethod
    def pdf(cls, name: str, content: bytes) -> Attachment:
        filename = name if name.lower().endswith(".pdf") else f"{name}.pdf"
        return cls(filename=filename, content=content)


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str
    attachment: Optional[Attachment] = None


@dataclass(frozen=True)
class EnvelopeDocument:
    """Un PDF de l'enveloppe de signature, avec son rôle (bail, acte, annexe)."""

    part: EnvelopePart
    filename: str
    content: bytes


@dataclass(frozen=True)
class SignatureEnvelope:
    """Ce qui part en signature : les documents, dans l'ordre, et le plan (qui signe et paraphe quoi)."""

    title: str
    plan: SignaturePlan
    documents: Tuple[EnvelopeDocument, ...]
    message: str = ""  # mot joint au mail d'invitation

    def __post_init__(self) -> None:
        names = [d.filename for d in self.documents]
        if len(set(names)) != len(names):
            raise ValueError(f"Deux documents de l'enveloppe portent le même nom : {names}")
        missing = {p.part for p in self.plan.parts} - {d.part for d in self.documents} - {EnvelopePart.ANNEX}
        if missing:
            raise ValueError(f"Document absent de l'enveloppe : {', '.join(sorted(m.value for m in missing))}")
