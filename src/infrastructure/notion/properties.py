"""Lecture typée des propriétés d'une page Notion (format de l'API publique)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Union


class NotionPage:
    """Vue en lecture seule sur une page renvoyée par l'API Notion."""

    def __init__(self, raw: Dict[str, Any]) -> None:
        self.id: str = raw["id"]
        self._properties: Dict[str, Any] = raw.get("properties", {})

    def _prop(self, name: str) -> Dict[str, Any]:
        return self._properties.get(name) or {}

    def text(self, name: str) -> str:
        """Titre ou texte riche : tous les segments concaténés (pas seulement le premier)."""
        prop = self._prop(name)
        segments = prop.get("title") or prop.get("rich_text") or []
        return "".join(s.get("plain_text") or s.get("text", {}).get("content", "") for s in segments).strip()

    def number(self, name: str) -> Optional[Union[int, float]]:
        prop = self._prop(name)
        if "formula" in prop:
            formula = prop["formula"] or {}
            return formula.get("number") if formula.get("type") == "number" else None
        return prop.get("number")

    def select(self, name: str) -> Optional[str]:
        option = self._prop(name).get("select")
        return option.get("name") if option else None

    def multi_select(self, name: str) -> List[str]:
        return [option["name"] for option in self._prop(name).get("multi_select") or []]

    def checkbox(self, name: str) -> bool:
        return bool(self._prop(name).get("checkbox"))

    def relation(self, name: str) -> List[str]:
        return [item["id"] for item in self._prop(name).get("relation") or []]

    def email(self, name: str) -> str:
        return self._prop(name).get("email") or ""

    def phone(self, name: str) -> str:
        return self._prop(name).get("phone_number") or ""
