"""Faux en mémoire qui implémentent les ports de l'application.

Ils héritent des ports : si un port gagne une méthode, les faux cassent à l'instanciation,
pas silencieusement.
"""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional, Tuple

from src.application.messages import (
    Document,
    DocumentKind,
    Email,
    LoadedLeases,
    SendingStatus,
    SignatureEnvelope,
    SignatureStatus,
    StoredFile,
)
from src.application.ports import (
    Clock,
    DocumentArchive,
    DocumentRenderer,
    EnvelopeSender,
    LeaseRepository,
    MailDeliveryError,
    Mailer,
    RentIndexSource,
    SignatureError,
)
from src.domain.lease import Lease
from src.domain.period import Month
from src.domain.rent_index import RentIndex


class RecordingRenderer(DocumentRenderer):
    def __init__(self) -> None:
        self.rendered: List[Document] = []

    def render(self, document: Document) -> bytes:
        self.rendered.append(document)
        return f"PDF {document.kind.name}".encode()


class InMemoryArchive(DocumentArchive):
    def __init__(self) -> None:
        self.documents: List[Document] = []
        self.receipts: Dict[Tuple[str, Month], List[StoredFile]] = {}
        self.deleted: List[Tuple[str, Month]] = []
        self.contents: Dict[str, bytes] = {}
        self.stored: Dict[Tuple[str, DocumentKind], StoredFile] = {}
        self.annexes: Dict[str, List[StoredFile]] = {}  # id du bien → annexes

    def store(self, document: Document, pdf: bytes) -> None:
        self.documents.append(document)
        if document.kind is DocumentKind.RECEIPT:
            self.add_receipt(document.lease, document.receipt.month, pdf)
        else:
            self.add_stored(document.lease, document.kind, pdf)

    def add_stored(self, lease: Lease, kind: DocumentKind, content: bytes = b"%PDF") -> StoredFile:
        file = StoredFile(id=f"file-{len(self.contents)}", name=f"{kind.name}_{lease.tenant.full_name}")
        self.stored[(lease.id, kind)] = file
        self.contents[file.id] = content
        return file

    def add_annex(self, lease: Lease, name: str, content: bytes = b"%PDF") -> StoredFile:
        file = StoredFile(id=f"file-{len(self.contents)}", name=name)
        self.annexes.setdefault(lease.property.id, []).append(file)
        self.contents[file.id] = content
        return file

    def find(self, document: Document) -> Optional[StoredFile]:
        return self.stored.get((document.lease.id, document.kind))

    def property_annexes(self, lease: Lease) -> List[StoredFile]:
        return list(self.annexes.get(lease.property.id, []))

    def add_receipt(self, lease: Lease, month: Month, content: bytes = b"%PDF") -> StoredFile:
        key = (lease.id, month)
        file = StoredFile(id=f"file-{len(self.contents)}", name=f"Quittance--{month.year}{month.month:02d}")
        self.receipts.setdefault(key, []).append(file)
        self.contents[file.id] = content
        return file

    def find_receipts(self, lease: Lease, month: Month) -> List[StoredFile]:
        return list(self.receipts.get((lease.id, month), []))

    def delete_receipts(self, lease: Lease, month: Month) -> int:
        self.deleted.append((lease.id, month))
        return len(self.receipts.pop((lease.id, month), []))

    def download(self, file: StoredFile) -> bytes:
        return self.contents[file.id]


class RecordingMailer(Mailer):
    def __init__(self, failing: bool = False) -> None:
        self.sent: List[Email] = []
        self.failing = failing

    def send(self, email: Email) -> None:
        if self.failing:
            raise MailDeliveryError("SMTP indisponible")
        self.sent.append(email)


class InMemoryLeaseRepository(LeaseRepository):
    def __init__(self, loaded: Optional[LoadedLeases] = None) -> None:
        self.loaded = loaded or LoadedLeases()
        self.statuses: Dict[str, SendingStatus] = {}
        self.signatures: Dict[str, Tuple[SignatureStatus, str]] = {}

    def load_pending(self) -> LoadedLeases:
        return self.loaded

    def record_sending_status(self, lease_id: str, status: SendingStatus) -> None:
        self.statuses[lease_id] = status

    def record_signature_status(self, lease_id: str, status: SignatureStatus, envelope_id: str = "") -> None:
        self.signatures[lease_id] = (status, envelope_id)


class FixedClock(Clock):
    def __init__(self, today: date) -> None:
        self._today = today

    def today(self) -> date:
        return self._today


class RecordingEnvelopeSender(EnvelopeSender):
    def __init__(self, failing: bool = False) -> None:
        self.sent: List[Tuple[SignatureEnvelope, bool]] = []
        self.failing = failing

    def send(self, envelope: SignatureEnvelope, *, draft: bool = False) -> str:
        if self.failing:
            raise SignatureError("Zoho Sign injoignable")
        self.sent.append((envelope, draft))
        return f"envelope-{len(self.sent)}"


class FixedRentIndices(RentIndexSource):
    def __init__(self, *indices: RentIndex) -> None:
        self.indices = list(indices)

    def published(self) -> List[RentIndex]:
        return self.indices
