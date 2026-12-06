"""Use case : envoyer le bail en signature électronique (bail, acte de caution, annexes du bien)."""
from __future__ import annotations

import logging
from typing import List

from src.application.messages import (
    Document,
    DocumentKind,
    EnvelopeDocument,
    PendingRequests,
    SignatureEnvelope,
    SignatureStatus,
    StoredFile,
)
from src.application.ports import DocumentArchive, EnvelopeSender, LeaseRepository
from src.domain.correspondence import signature_invitation
from src.domain.lease import Lease
from src.domain.parties import Landlord
from src.domain.signature import EnvelopePart, SignaturePlan

log = logging.getLogger(__name__)


class SignatureRequestRefused(Exception):
    """La demande ne peut pas partir : déjà envoyée, ou documents absents."""


class EnvelopeSentButNotRecorded(Exception):
    """L'enveloppe est partie mais son statut n'a pas pu être enregistré : à reporter à la main."""


class RequestLeaseSignature:
    """Rassemble les PDF du bail, construit le plan de signature et envoie l'enveloppe.

    - Une enveloppe déjà envoyée (identifiant connu) n'est jamais renvoyée.
    - Le bail et l'acte doivent déjà être générés : on envoie ce qui est rangé, pas un nouveau rendu.
    - Envoi réel : statut « Envoyé » et identifiant enregistrés, ou « Échec » et l'erreur remonte.
    - Brouillon (`draft`) : enveloppe créée sans envoi, à relire ; rien n'est enregistré.
    """

    def __init__(
        self, archive: DocumentArchive, sender: EnvelopeSender, repository: LeaseRepository, landlord: Landlord
    ) -> None:
        self._archive = archive
        self._sender = sender
        self._repository = repository
        self._landlord = landlord

    def execute(self, lease: Lease, requests: PendingRequests, *, draft: bool = False) -> str:
        if requests.signature_id:
            raise SignatureRequestRefused(
                f"enveloppe déjà envoyée ({requests.signature_id}) : pas de second envoi ; "
                "vider l'identifiant pour renvoyer"
            )
        try:
            envelope = self.envelope(lease)
            for line in describe(envelope):
                log.info("%s", line)
            envelope_id = self._sender.send(envelope, draft=draft)
        except Exception:
            if not draft:
                self._repository.record_signature_status(lease.id, SignatureStatus.FAILED)
            raise
        if draft:
            log.info("Brouillon %s pour %s : rien n'est envoyé ni enregistré", envelope_id, lease.tenant.full_name)
            return envelope_id
        try:
            self._repository.record_signature_status(lease.id, SignatureStatus.SENT, envelope_id)
        except Exception as error:
            raise EnvelopeSentButNotRecorded(
                f"enveloppe {envelope_id} envoyée, mais statut non enregistré ({error}) : "
                "reporter l'identifiant à la main pour éviter un second envoi"
            ) from error
        log.info("Bail de %s envoyé en signature : enveloppe %s", lease.tenant.full_name, envelope_id)
        return envelope_id

    def envelope(self, lease: Lease) -> SignatureEnvelope:
        plan = SignaturePlan.for_lease(lease, self._landlord)
        documents = [self._generated(lease, DocumentKind.LEASE, EnvelopePart.LEASE)]
        if plan.part(EnvelopePart.CAUTION_ACT) is not None:
            documents.append(self._generated(lease, DocumentKind.CAUTION_ACT, EnvelopePart.CAUTION_ACT))
        documents += [self._document(EnvelopePart.ANNEX, file) for file in self._archive.property_annexes(lease)]
        letter = signature_invitation(lease, self._landlord.full_name)
        return SignatureEnvelope(title=letter.subject, plan=plan, documents=tuple(documents), message=letter.body)

    def _generated(self, lease: Lease, kind: DocumentKind, part: EnvelopePart) -> EnvelopeDocument:
        file = self._archive.find(Document(kind, lease))
        if file is None:
            raise SignatureRequestRefused(f"{kind.value} introuvable dans les documents rangés : le générer d'abord")
        return self._document(part, file)

    def _document(self, part: EnvelopePart, file: StoredFile) -> EnvelopeDocument:
        filename = file.name if file.name.lower().endswith(".pdf") else f"{file.name}.pdf"
        return EnvelopeDocument(part, filename, self._archive.download(file))


def describe(envelope: SignatureEnvelope) -> List[str]:
    """Résumé lisible de l'enveloppe, pour le journal."""
    lines = [f"Enveloppe « {envelope.title} »"]
    lines += [f"  {d.part.value} : {d.filename} ({len(d.content) / 1e6:.1f} Mo)" for d in envelope.documents]
    lines += [
        f"  {s.role.value} {s.full_name} <{s.email}>, ordre {s.signing_order}, code par {s.verification.value}"
        for s in envelope.plan.signers
    ]
    return lines
