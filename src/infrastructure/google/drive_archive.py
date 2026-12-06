"""DocumentArchive sur Google Drive.

Arborescence : documents du bail dans le dossier des baux ; quittances dans
<dossier du bien>/<année>/Recettes/AT.
"""
from __future__ import annotations

import io
from typing import Any, Dict, Iterator, List, Mapping, Tuple

from googleapiclient.http import MediaIoBaseUpload

from src.application.messages import Document, DocumentKind, StoredFile
from src.application.ports import DocumentArchive
from src.domain.lease import Lease
from src.domain.period import Month
from src.infrastructure.google.naming import document_name, receipt_pattern

FOLDER_MIME = "application/vnd.google-apps.folder"
PDF_MIME = "application/pdf"
RECEIPTS_PATH = ("Recettes", "AT")


class ArchiveError(Exception):
    pass


class GoogleDriveArchive(DocumentArchive):
    def __init__(self, drive: Any, leases_folder_id: str, property_folders: Mapping[str, str]) -> None:
        self._drive = drive
        self._leases_folder_id = leases_folder_id
        self._property_folders = dict(property_folders)  # id de page Notion du bien → dossier Drive
        self._folder_cache: Dict[Tuple[str, str], str] = {}

    def store(self, document: Document, pdf: bytes) -> None:
        """Range le PDF. Un document du même nom déjà rangé est remplacé, pas dupliqué.

        Le premier fichier trouvé reçoit le nouveau contenu (même ID ; Drive garde l'ancienne version
        dans son historique). Les doublons laissés par l'ancien code partent à la corbeille.
        """
        if document.kind is DocumentKind.RECEIPT:
            folder = self._receipts_folder(document.lease, document.receipt.month)
        else:
            folder = self._leases_folder_id
        name = document_name(document)
        media = MediaIoBaseUpload(io.BytesIO(pdf), mimetype=PDF_MIME)
        existing = list(self._list(folder, mime_type=PDF_MIME, name=name))
        if not existing:
            self._drive.files().create(
                body={"name": name, "parents": [folder], "mimeType": PDF_MIME}, media_body=media, fields="id"
            ).execute()
            return
        kept, *duplicates = existing
        self._drive.files().update(fileId=kept.id, media_body=media, fields="id").execute()
        for duplicate in duplicates:
            self._drive.files().update(fileId=duplicate.id, body={"trashed": True}, fields="id").execute()

    def find_receipts(self, lease: Lease, month: Month) -> List[StoredFile]:
        pattern = receipt_pattern(lease, month)
        folder = self._receipts_folder(lease, month)
        return [f for f in self._list(folder, mime_type=PDF_MIME) if pattern.match(f.name)]

    def delete_receipts(self, lease: Lease, month: Month) -> int:
        pattern = receipt_pattern(lease, month)
        folder = self._receipts_folder(lease, month)
        matching = [f for f in self._list(folder) if pattern.match(f.name)]
        for file in matching:
            self._drive.files().delete(fileId=file.id).execute()
        return len(matching)

    def download(self, file: StoredFile) -> bytes:
        return self._drive.files().get_media(fileId=file.id).execute()

    def _receipts_folder(self, lease: Lease, month: Month) -> str:
        root = self._property_folders.get(lease.property.id)
        if root is None:
            raise ArchiveError(f"Aucun dossier Drive configuré pour le bien {lease.property.address}")
        folder = root
        for name in (str(month.year), *RECEIPTS_PATH):
            folder = self._subfolder(folder, name)
        return folder

    def _subfolder(self, parent: str, name: str) -> str:
        key = (parent, name)
        if key not in self._folder_cache:
            query = f"'{parent}' in parents and name = '{name}' and mimeType = '{FOLDER_MIME}' and trashed = false"
            found = self._drive.files().list(q=query, fields="files(id, name)").execute().get("files", [])
            if found:
                self._folder_cache[key] = found[0]["id"]
            else:
                created = self._drive.files().create(
                    body={"name": name, "mimeType": FOLDER_MIME, "parents": [parent]}, fields="id"
                ).execute()
                self._folder_cache[key] = created["id"]
        return self._folder_cache[key]

    def _list(self, folder: str, mime_type: str = "", name: str = "") -> Iterator[StoredFile]:
        query = f"'{folder}' in parents and trashed = false"
        if mime_type:
            query += f" and mimeType = '{mime_type}'"
        if name:
            escaped = name.replace("\\", "\\\\").replace("'", "\\'")
            query += f" and name = '{escaped}'"
        page_token = None
        while True:
            response = self._drive.files().list(
                q=query, fields="nextPageToken, files(id, name)", pageSize=1000, pageToken=page_token
            ).execute()
            for item in response.get("files", []):
                yield StoredFile(id=item["id"], name=item["name"])
            page_token = response.get("nextPageToken")
            if not page_token:
                return
