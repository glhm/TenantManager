"""DocumentRenderer : copie du modèle Google Docs, remplacement des placeholders, export PDF."""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Mapping

from src.application.messages import Document, DocumentKind
from src.application.ports import DocumentRenderer
from src.infrastructure.google.naming import document_name
from src.infrastructure.google.templates import Placeholders, build_placeholders


def replace_requests(placeholders: Placeholders) -> List[Dict[str, Any]]:
    return [
        {
            "replaceAllText": {
                "containsText": {"text": f"{{{{{key}}}}}", "matchCase": True},
                "replaceText": value,
            }
        }
        for key, value in placeholders.items()
    ]


class GoogleDocsRenderer(DocumentRenderer):
    def __init__(
        self,
        drive: Any,
        docs: Any,
        template_ids: Mapping[DocumentKind, str],
        placeholders: Callable[[Document], Placeholders] = build_placeholders,
    ) -> None:
        self._drive = drive
        self._docs = docs
        self._template_ids = dict(template_ids)
        self._placeholders = placeholders

    def render(self, document: Document) -> bytes:
        """Travaille sur une copie temporaire du modèle, supprimée même en cas d'erreur."""
        template_id = self._template_ids[document.kind]
        # La copie porte le nom final : Google l'inscrit comme titre du PDF exporté.
        copy = self._drive.files().copy(fileId=template_id, body={"name": document_name(document)}).execute()
        try:
            self._docs.documents().batchUpdate(
                documentId=copy["id"], body={"requests": replace_requests(self._placeholders(document))}
            ).execute()
            return self._drive.files().export(fileId=copy["id"], mimeType="application/pdf").execute()
        finally:
            self._drive.files().delete(fileId=copy["id"]).execute()
