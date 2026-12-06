"""Traite les demandes en attente : chaque case cochée devient l'exécution d'un use case."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List, Optional

from src.application.generate_documents import GenerateLeaseDocuments, GenerateReceipts
from src.application.messages import LoadedLeases, PendingLease
from src.application.ports import LeaseRepository
from src.application.request_signature import RequestLeaseSignature
from src.application.send_monthly_receipt import SendMonthlyReceipt

log = logging.getLogger(__name__)


@dataclass
class Report:
    processed: int = 0
    errors: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


class ProcessPendingRequests:
    """Charge les baux avec une demande en attente et exécute les use cases correspondants.

    Les erreurs sont isolées bail par bail : un bail incomplet ou une API en échec pour un locataire
    n'empêche pas de traiter les autres.

    Trois modes, exclusifs : tout sauf la signature (défaut), envois de quittances seuls (Lambda),
    signatures seules (`signature=True`, lancé à la main ; `draft` : brouillons sans envoi).
    """

    def __init__(
        self,
        repository: LeaseRepository,
        generate_lease_documents: GenerateLeaseDocuments,
        generate_receipts: GenerateReceipts,
        send_monthly_receipt: SendMonthlyReceipt,
        request_signature: Optional[RequestLeaseSignature] = None,
    ) -> None:
        self._repository = repository
        self._generate_lease_documents = generate_lease_documents
        self._generate_receipts = generate_receipts
        self._send_monthly_receipt = send_monthly_receipt
        self._request_signature = request_signature

    def run(self, *, sending_only: bool = False, signature: bool = False, draft: bool = False) -> Report:
        """Tout traiter sauf la signature, seulement les envois de quittances, ou seulement les signatures."""
        if signature and sending_only:
            raise ValueError("Signature et envoi des quittances seul : modes exclusifs")
        if draft and not signature:
            raise ValueError("Le brouillon ne concerne que la signature")
        if signature and self._request_signature is None:
            raise ValueError("Signature demandée sans service de signature configuré")
        report = Report()
        loaded = self._repository.load_pending()
        if signature:
            return self._sign(loaded, draft, report)

        for rejected in loaded.rejected:
            report.errors.append(f"{rejected.label} : {rejected.reason}")
            log.error("Bail rejeté %s : %s", rejected.label, rejected.reason)
            if rejected.requests is not None and rejected.requests.wants_receipt_sent:
                self._send_monthly_receipt.report_failure(
                    rejected.lease_id, rejected.label, f"bail incomplet dans Notion ({rejected.reason})"
                )

        for item in loaded.pending:
            try:
                self._process(item, sending_only)
                report.processed += 1
            except Exception as error:  # isolation volontaire : on continue avec les autres baux
                log.exception("Échec du traitement de %s", item.lease.tenant.full_name)
                report.errors.append(f"{item.lease.tenant.full_name} : {error}")
        return report

    def _sign(self, loaded: LoadedLeases, draft: bool, report: Report) -> Report:
        assert self._request_signature is not None
        for rejected in loaded.rejected:
            if rejected.requests is None or rejected.requests.send_for_signature:
                report.errors.append(f"{rejected.label} : {rejected.reason}")
                log.error("Bail rejeté %s : %s", rejected.label, rejected.reason)
        for item in loaded.pending:
            if not item.requests.send_for_signature:
                continue
            try:
                self._request_signature.execute(item.lease, item.requests, draft=draft)
                report.processed += 1
            except Exception as error:  # isolation volontaire, comme pour les autres demandes
                log.exception("Échec de l'envoi en signature de %s", item.lease.tenant.full_name)
                report.errors.append(f"{item.lease.tenant.full_name} : {error}")
        return report

    def _process(self, item: PendingLease, sending_only: bool) -> None:
        lease, requests = item.lease, item.requests
        if not sending_only:
            if requests.generate_lease:
                self._generate_lease_documents.execute(lease)
            if requests.generate_receipts:
                self._generate_receipts.execute(lease, requests.receipt_years)
        if requests.wants_receipt_sent:
            self._send_monthly_receipt.execute(lease)
        if requests.send_for_signature and not sending_only:
            log.info("Signature demandée pour %s : à lancer avec --signature", lease.tenant.full_name)
