"""Client HTTP minimal pour l'API publique Notion."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import requests

API_URL = "https://api.notion.com/v1"
API_VERSION = "2022-06-28"


class NotionClient:
    def __init__(self, token: str, session: Optional[requests.Session] = None, timeout: float = 30) -> None:
        if not token:
            raise ValueError("Jeton d'API Notion manquant")
        self._session = session or requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Notion-Version": API_VERSION,
                "Content-Type": "application/json",
            }
        )
        self._timeout = timeout

    def query_database(self, database_id: str, filter: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Toutes les pages qui correspondent au filtre (l'API pagine par 100)."""
        pages: List[Dict[str, Any]] = []
        body: Dict[str, Any] = {"page_size": 100}
        if filter:
            body["filter"] = filter
        while True:
            data = self._call("POST", f"/databases/{database_id}/query", json=body)
            pages.extend(data.get("results", []))
            if not data.get("has_more"):
                return pages
            body["start_cursor"] = data["next_cursor"]

    def get_page(self, page_id: str) -> Dict[str, Any]:
        return self._call("GET", f"/pages/{page_id}")

    def update_page(self, page_id: str, properties: Dict[str, Any]) -> None:
        self._call("PATCH", f"/pages/{page_id}", json={"properties": properties})

    def _call(self, method: str, path: str, **kwargs: Any) -> Dict[str, Any]:
        response = self._session.request(method, f"{API_URL}{path}", timeout=self._timeout, **kwargs)
        response.raise_for_status()
        return response.json()
