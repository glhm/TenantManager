"""Ports : ce dont les use cases ont besoin, sans savoir qui le fournit.

Classes abstraites plutôt que Protocol : un adaptateur ou un faux de test qui oublie une méthode
échoue dès son instanciation, pas au premier appel.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import List, Optional, Sequence

from src.application.messages import (
    Document,
    Email,
    LoadedLeases,
    SendingStatus,
    SignatureEnvelope,
    SignatureStatus,
    StoredFile,
)
from src.domain.lease import Lease
from src.domain.period import Month
from src.domain.rent_index import RentIndex


class LeaseRepository(ABC):
    @abstractmethod
    def load_pending(self) -> LoadedLeases:
        """Baux pour lesquels au moins une action est demandée, et lignes rejetées."""

    @abstractmethod
    def record_sending_status(self, lease_id: str, status: SendingStatus) -> None:
        """Enregistre le résultat de l'envoi de la quittance."""

    @abstractmethod
    def record_signature_status(self, lease_id: str, status: SignatureStatus, envelope_id: str = "") -> None:
        """Enregistre le résultat de l'envoi en signature.

        Envoyé : l'identifiant de l'enveloppe est gardé et la demande est close (case décochée).
        Échec : la demande reste ouverte, pour relancer après correction.
        """


class DocumentRenderer(ABC):
    @abstractmethod
    def render(self, document: Document) -> bytes:
        """Produit le PDF du document."""


class DocumentArchive(ABC):
    @abstractmethod
    def store(self, document: Document, pdf: bytes) -> None:
        """Range le PDF à sa place (dossier des baux, dossier des quittances du bien...).

        Un document déjà rangé sous le même nom est remplacé : regénérer ne crée pas de doublon.
        """

    @abstractmethod
    def find(self, document: Document) -> Optional[StoredFile]:
        """Le document déjà rangé sous son nom (bail, acte...), ou None s'il n'a pas été généré."""

    @abstractmethod
    def property_annexes(self, lease: Lease) -> List[StoredFile]:
        """Annexes du bien jointes au bail (diagnostics, notice d'information), dans l'ordre d'envoi."""

    @abstractmethod
    def find_receipts(self, lease: Lease, month: Month) -> List[StoredFile]:
        """Quittances déjà rangées pour ce bail et ce mois."""

    @abstractmethod
    def delete_receipts(self, lease: Lease, month: Month) -> int:
        """Supprime les quittances de ce bail pour ce mois ; renvoie le nombre supprimé."""

    @abstractmethod
    def download(self, file: StoredFile) -> bytes:
        """Contenu d'un document rangé."""


class MailDeliveryError(Exception):
    """Le mail n'a pas pu être envoyé."""


class Mailer(ABC):
    @abstractmethod
    def send(self, email: Email) -> None:
        """Envoie le mail ; lève MailDeliveryError en cas d'échec."""


class Clock(ABC):
    @abstractmethod
    def today(self) -> date:
        """Date du jour."""


class RentIndexUnavailable(Exception):
    """Les IRL publiés n'ont pas pu être lus (service injoignable, réponse illisible)."""


class RentIndexSource(ABC):
    @abstractmethod
    def published(self) -> Sequence[RentIndex]:
        """Les derniers IRL publiés (au moins une année). Lève RentIndexUnavailable en cas d'échec."""


class SignatureError(Exception):
    """L'enveloppe n'a pas pu être créée ou envoyée."""


class EnvelopeSender(ABC):
    @abstractmethod
    def send(self, envelope: SignatureEnvelope, *, draft: bool = False) -> str:
        """Crée l'enveloppe, pose les champs et l'envoie aux signataires ; renvoie son identifiant.

        En brouillon, rien n'est envoyé : l'enveloppe reste à relire dans le service de signature.
        Lève SignatureError en cas d'échec.
        """
