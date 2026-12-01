"""Use cases de génération : documents du bail et quittances."""
from __future__ import annotations

import logging
from typing import Iterable

from src.application.messages import Document, DocumentKind
from src.application.ports import DocumentArchive, DocumentRenderer
from src.domain.lease import Lease

log = logging.getLogger(__name__)


class _DocumentProducer:
    """Rendre puis ranger : la séquence commune à tous les documents."""

    def __init__(self, renderer: DocumentRenderer, archive: DocumentArchive) -> None:
        self._renderer = renderer
        self._archive = archive

    def _produce(self, document: Document) -> None:
        pdf = self._renderer.render(document)
        self._archive.store(document, pdf)
        log.info("Document produit (%s) pour %s", document.kind.value, document.lease.tenant.full_name)


class GenerateLeaseDocuments(_DocumentProducer):
    """Bail, plus l'acte de cautionnement si le garant l'exige."""

    def execute(self, lease: Lease) -> None:
        self._produce(Document(DocumentKind.LEASE, lease))
        if lease.requires_caution_act():
            self._produce(Document(DocumentKind.CAUTION_ACT, lease))


class GenerateReceipts(_DocumentProducer):
    """Attestation de dépôt de garantie et quittances des années demandées.

    Idempotent : regénérer un mois remplace sa quittance, et les quittances des mois postérieurs au
    départ sont supprimées.
    """

    def execute(self, lease: Lease, years: Iterable[int]) -> int:
        self._produce(Document(DocumentKind.DEPOSIT_CERTIFICATE, lease))
        generated = 0
        for year in sorted(set(years)):
            for month in lease.months_after_departure(year):
                self._archive.delete_receipts(lease, month)
            for receipt in lease.receipts_for_year(year):
                self._archive.delete_receipts(lease, receipt.month)
                self._produce(Document(DocumentKind.RECEIPT, lease, receipt))
                generated += 1
        return generated
