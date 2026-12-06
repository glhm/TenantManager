"""LeaseRepository adossé à la base Notion « Locataires » et à ses bases liées."""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import requests as requests_lib

from src.application.messages import LoadedLeases, PendingLease, RejectedLease, SendingStatus, SignatureStatus
from src.application.ports import LeaseRepository
from src.domain.lease import Lease
from src.infrastructure.notion import mappers
from src.infrastructure.notion.client import NotionClient
from src.infrastructure.notion.properties import NotionPage
from src.infrastructure.notion.schema import SendingStatusOptions, SignatureStatusOptions, Tenants

log = logging.getLogger(__name__)

# Une ligne n'est chargée que si au moins une action est demandée.
PENDING_FILTER = {
    "or": [
        {"property": Tenants.GENERATE_LEASE, "checkbox": {"equals": True}},
        {"property": Tenants.GENERATE_RECEIPTS, "checkbox": {"equals": True}},
        {"property": Tenants.SEND_RECEIPT, "checkbox": {"equals": True}},
        {"property": Tenants.SEND_FOR_SIGNATURE, "checkbox": {"equals": True}},
    ]
}

_STATUS_OPTIONS = {
    SendingStatus.READY: SendingStatusOptions.READY,
    SendingStatus.SUCCESS: SendingStatusOptions.SUCCESS,
    SendingStatus.FAILURE: SendingStatusOptions.FAILURE,
}

_SIGNATURE_OPTIONS = {
    SignatureStatus.SENT: SignatureStatusOptions.SENT,
    SignatureStatus.FAILED: SignatureStatusOptions.FAILED,
    SignatureStatus.SIGNED: SignatureStatusOptions.SIGNED,
}


class NotionLeaseRepository(LeaseRepository):
    def __init__(self, client: NotionClient, tenants_database_id: str) -> None:
        self._client = client
        self._tenants_database_id = tenants_database_id

    def load_pending(self) -> LoadedLeases:
        loaded = LoadedLeases()
        cache: Dict[str, NotionPage] = {}  # biens, chambres, loyers partagés entre plusieurs baux
        for raw in self._client.query_database(self._tenants_database_id, filter=PENDING_FILTER):
            page = NotionPage(raw)
            requests = mappers.to_requests(page)
            try:
                loaded.pending.append(PendingLease(self._build_lease(page, cache), requests))
            except mappers.NotionMappingError as error:
                loaded.rejected.append(RejectedLease(page.id, mappers.label(page), str(error), requests))
            except requests_lib.RequestException as error:
                reason = f"page liée inaccessible ({error})"
                loaded.rejected.append(RejectedLease(page.id, mappers.label(page), reason, requests))
        log.info("%d bail(s) à traiter, %d rejeté(s)", len(loaded.pending), len(loaded.rejected))
        return loaded

    def record_sending_status(self, lease_id: str, status: SendingStatus) -> None:
        option = _STATUS_OPTIONS.get(status)
        if option is None:
            raise ValueError(f"Statut non enregistrable dans Notion : {status}")
        self._client.update_page(lease_id, {Tenants.SENDING_STATUS: {"select": {"name": option}}})

    def record_signature_status(self, lease_id: str, status: SignatureStatus, envelope_id: str = "") -> None:
        properties: Dict[str, Any] = {Tenants.SIGNATURE_STATUS: {"select": {"name": _SIGNATURE_OPTIONS[status]}}}
        if envelope_id:
            properties[Tenants.SIGNATURE_ID] = {"rich_text": [{"text": {"content": envelope_id}}]}
        if status is SignatureStatus.SENT:
            properties[Tenants.SEND_FOR_SIGNATURE] = {"checkbox": False}
        self._client.update_page(lease_id, properties)

    def _build_lease(self, page: NotionPage, cache: Dict[str, NotionPage]) -> Lease:
        ids = mappers.related_ids(page)
        guarantor: Optional[NotionPage] = self._page(ids.guarantor, cache) if ids.guarantor else None
        return mappers.to_lease(
            page,
            property_page=self._page(ids.property, cache),
            room_page=self._page(ids.room, cache),
            rent_page=self._page(ids.rent, cache),
            guarantor_page=guarantor,
        )

    def _page(self, page_id: str, cache: Dict[str, NotionPage]) -> NotionPage:
        if page_id not in cache:
            cache[page_id] = NotionPage(self._client.get_page(page_id))
        return cache[page_id]
