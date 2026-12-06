"""Composition root : le seul endroit qui connaît toutes les classes concrètes et les assemble."""
from __future__ import annotations

from typing import Mapping, Optional

from src.application.generate_documents import GenerateLeaseDocuments, GenerateReceipts
from src.application.process_pending_requests import ProcessPendingRequests
from src.application.request_signature import RequestLeaseSignature
from src.application.send_monthly_receipt import SendMonthlyReceipt
from src.domain.parties import Landlord
from src.entrypoints.settings import Settings
from src.infrastructure.google.auth import build_services, load_credentials
from src.infrastructure.google.docs_renderer import GoogleDocsRenderer
from src.infrastructure.google.drive_archive import GoogleDriveArchive
from src.infrastructure.google.gmail import GmailMailer
from src.infrastructure.notion.client import NotionClient
from src.infrastructure.notion.repository import NotionLeaseRepository
from src.infrastructure.insee import InseeRentIndexSource
from src.infrastructure.system_clock import ParisClock
from src.infrastructure.zoho.client import ZohoCredentials, ZohoSignClient
from src.infrastructure.zoho.envelope_sender import ZohoEnvelopeSender


def zoho_credentials(env: Mapping[str, str]) -> ZohoCredentials:
    """Identifiants Zoho Sign (fichier .env du projet sign) ; une valeur manquante est nommée."""
    return ZohoCredentials(
        accounts_url=env.get("ZOHO_ACCOUNTS_URL", ""),
        sign_url=env.get("ZOHO_SIGN_URL", ""),
        client_id=env.get("ZOHO_CLIENT_ID", ""),
        client_secret=env.get("ZOHO_CLIENT_SECRET", ""),
        refresh_token=env.get("ZOHO_REFRESH_TOKEN", ""),
    )


def build_application(
    settings: Settings, zoho: Optional[ZohoCredentials] = None, zoho_testing: bool = False
) -> ProcessPendingRequests:
    """Sans identifiants Zoho (Lambda, génération), la signature n'est pas branchée.

    `zoho_testing` : envois de test Zoho (filigrane, sans crédit), pour les essais.
    """
    google = build_services(
        load_credentials(
            token_json=settings.google_token_json,
            token_file=settings.google_token_file,
            client_secret_json=settings.google_client_secret_json,
        )
    )

    repository = NotionLeaseRepository(NotionClient(settings.notion_token), settings.tenants_database_id)
    renderer = GoogleDocsRenderer(google.drive, google.docs, settings.template_ids)
    archive = GoogleDriveArchive(
        google.drive, settings.leases_folder_id, settings.property_folders, settings.property_annexes
    )
    mailer = GmailMailer(google.gmail)
    request_signature = None
    if zoho is not None:
        request_signature = RequestLeaseSignature(
            archive,
            ZohoEnvelopeSender(ZohoSignClient(zoho), testing=zoho_testing),
            repository,
            Landlord(full_name=settings.owner_name, email=settings.owner_email),
        )

    return ProcessPendingRequests(
        repository=repository,
        generate_lease_documents=GenerateLeaseDocuments(renderer, archive, InseeRentIndexSource(), ParisClock()),
        generate_receipts=GenerateReceipts(renderer, archive),
        send_monthly_receipt=SendMonthlyReceipt(
            archive,
            mailer,
            repository,
            ParisClock(),
            owner_email=settings.owner_email,
            owner_name=settings.owner_name,
        ),
        request_signature=request_signature,
    )
