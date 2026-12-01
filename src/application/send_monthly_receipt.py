"""Use case : envoyer au locataire la quittance du mois en cours."""
from __future__ import annotations

import logging

from src.application.messages import Attachment, Email, SendingStatus, StoredFile
from src.application.ports import Clock, DocumentArchive, LeaseRepository, MailDeliveryError, Mailer
from src.domain.correspondence import receipt_cover_letter
from src.domain.lease import Lease
from src.domain.period import Month

log = logging.getLogger(__name__)


class ReceiptNotSendable(Exception):
    """La quittance ne peut pas être envoyée (introuvable, en double, pas d'adresse...)."""


class SendMonthlyReceipt:
    """Retrouve la quittance du mois, l'envoie au locataire et enregistre le résultat.

    En cas de problème, le bailleur reçoit une alerte par mail et le statut passe à « échec ».
    """

    def __init__(
        self,
        archive: DocumentArchive,
        mailer: Mailer,
        repository: LeaseRepository,
        clock: Clock,
        owner_email: str,
        owner_name: str,
    ) -> None:
        self._archive = archive
        self._mailer = mailer
        self._repository = repository
        self._clock = clock
        self._owner_email = owner_email
        self._owner_name = owner_name

    def execute(self, lease: Lease) -> SendingStatus:
        month = Month.of(self._clock.today())
        name = lease.tenant.full_name
        try:
            file = self._single_receipt(lease, month)
            if not lease.tenant.email:
                raise ReceiptNotSendable("adresse mail du locataire manquante")
            content = self._archive.download(file)
        except ReceiptNotSendable as problem:
            return self.report_failure(lease.id, name, str(problem))

        letter = receipt_cover_letter(lease.tenant, month, landlord_name=self._owner_name)
        try:
            self._mailer.send(
                Email(
                    to=lease.tenant.email,
                    subject=letter.subject,
                    body=letter.body,
                    attachment=Attachment.pdf(file.name, content),
                )
            )
        except MailDeliveryError as error:
            log.error("Échec de l'envoi de la quittance à %s : %s", name, error)
            self._repository.record_sending_status(lease.id, SendingStatus.FAILURE)
            return SendingStatus.FAILURE

        self._repository.record_sending_status(lease.id, SendingStatus.SUCCESS)
        log.info("Quittance %02d/%d envoyée à %s", month.month, month.year, name)
        return SendingStatus.SUCCESS

    def report_failure(self, lease_id: str, label: str, reason: str) -> SendingStatus:
        """Alerte le bailleur et marque l'envoi en échec (utilisé aussi pour les baux rejetés)."""
        log.error("Quittance non envoyée pour %s : %s", label, reason)
        try:
            self._mailer.send(
                Email(
                    to=self._owner_email,
                    subject=f"[ERREUR] Quittance non envoyée pour {label}",
                    body=f"Détails de l'erreur : {reason}",
                )
            )
        except MailDeliveryError as error:
            log.error("Alerte au bailleur impossible : %s", error)
        self._repository.record_sending_status(lease_id, SendingStatus.FAILURE)
        return SendingStatus.FAILURE

    def _single_receipt(self, lease: Lease, month: Month) -> StoredFile:
        files = self._archive.find_receipts(lease, month)
        period = f"{month.month:02d}/{month.year}"
        if not files:
            raise ReceiptNotSendable(f"aucune quittance trouvée pour {period}")
        if len(files) > 1:
            raise ReceiptNotSendable(f"{len(files)} quittances trouvées pour {period}")
        return files[0]
