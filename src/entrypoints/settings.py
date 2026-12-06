"""Configuration : identifiants Notion/Google (src/conf/info_apis.py) et secrets.

Les secrets viennent d'un dictionnaire de variables (environnement, .env local ou SSM, voir secrets.py).
Ils sont exclus du repr pour ne jamais apparaître dans un log ou un print.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Optional, Sequence

from src.application.messages import DocumentKind


class ConfigurationError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    notion_token: str = field(repr=False)
    tenants_database_id: str
    template_ids: Mapping[DocumentKind, str]
    leases_folder_id: str
    property_folders: Mapping[str, str]
    owner_email: str
    owner_name: str
    google_token_json: Optional[str] = field(default=None, repr=False)  # Lambda : jeton lu dans SSM
    google_token_file: Optional[Path] = None  # local : ~/.config/baux-generateur/token.json
    google_client_secret_json: Optional[str] = field(default=None, repr=False)
    property_annexes: Mapping[str, Sequence[str]] = field(default_factory=dict)  # bien → IDs Drive des annexes

    @classmethod
    def from_environment(cls, env: Mapping[str, str] = os.environ, token_file: Optional[Path] = None) -> Settings:
        from src.conf import info_apis as ids

        def required(name: str) -> str:
            value = env.get(name)
            if not value:
                raise ConfigurationError(f"La variable d'environnement {name} n'est pas définie")
            return value

        return cls(
            notion_token=required("NOTION_API_SECRET"),
            tenants_database_id=ids.DATABASE_IDS["locataire"],
            template_ids={
                DocumentKind.LEASE: ids.ID_TEMPLATE_BAIL_MEUBLE,
                DocumentKind.CAUTION_ACT: ids.CAUTION_ID,
                DocumentKind.DEPOSIT_CERTIFICATE: ids.TEMPLATE_ATTESTATION_RECE_CAUTION_ID,
                DocumentKind.RECEIPT: ids.TEMPLATE_QUITTANCE_ID,
            },
            leases_folder_id=ids.ID_REPO_BAUX,
            property_folders=ids.MAP_PAGE_NOTION_BIEN_TO_REPO,
            owner_email=required("MAIL_PERSO"),
            owner_name=env.get("NOM_BAILLEUR", "Guilhem Gerbault"),
            google_token_json=env.get("GOOGLE_TOKEN_JSON"),
            google_token_file=token_file,
            google_client_secret_json=env.get("GOOGLE_CLIENT_SECRET_JSON"),
            property_annexes=ids.MAP_PAGE_NOTION_BIEN_TO_ANNEXES,
        )
