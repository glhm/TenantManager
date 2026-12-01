"""Composition root : le seul endroit qui connaît toutes les classes concrètes et les assemble."""
from __future__ import annotations

from src.application.generate_documents import GenerateLeaseDocuments, GenerateReceipts
from src.application.process_pending_requests import ProcessPendingRequests
from src.application.send_monthly_receipt import SendMonthlyReceipt
from src.entrypoints.settings import Settings
from src.infrastructure.google.auth import build_services, load_credentials
from src.infrastructure.google.docs_renderer import GoogleDocsRenderer
from src.infrastructure.google.drive_archive import GoogleDriveArchive
from src.infrastructure.google.gmail import GmailMailer
from src.infrastructure.notion.client import NotionClient
from src.infrastructure.notion.repository import NotionLeaseRepository
from src.infrastructure.system_clock import ParisClock


def build_application(settings: Settings) -> ProcessPendingRequests:
    google = build_services(
        load_credentials(
            token_json=settings.google_token_json,
            token_file=settings.google_token_file,
            client_secret_json=settings.google_client_secret_json,
        )
    )

    repository = NotionLeaseRepository(NotionClient(settings.notion_token), settings.tenants_database_id)
    renderer = GoogleDocsRenderer(google.drive, google.docs, settings.template_ids)
    archive = GoogleDriveArchive(google.drive, settings.leases_folder_id, settings.property_folders)
    mailer = GmailMailer(google.gmail)

    return ProcessPendingRequests(
        repository=repository,
        generate_lease_documents=GenerateLeaseDocuments(renderer, archive),
        generate_receipts=GenerateReceipts(renderer, archive),
        send_monthly_receipt=SendMonthlyReceipt(
            archive,
            mailer,
            repository,
            ParisClock(),
            owner_email=settings.owner_email,
            owner_name=settings.owner_name,
        ),
    )
