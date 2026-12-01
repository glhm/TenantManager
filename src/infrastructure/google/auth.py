"""Identifiants OAuth Google et construction des clients d'API.

Le jeton est enregistré en JSON (format officiel de google-auth), jamais en pickle : un pickle peut
exécuter du code au chargement. Le même jeton sert partout : chaîne JSON lue dans SSM pour la Lambda,
fichier token.json en local. Aucune nouvelle autorisation n'est nécessaire pour passer de l'un à l'autre.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = [
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/gmail.send",
]
LEGACY_TOKEN_NAME = "token.pickle"


@dataclass(frozen=True)
class GoogleServices:
    drive: Any
    docs: Any
    gmail: Any


def load_credentials(
    *,
    token_json: Optional[str] = None,
    token_file: Optional[Path] = None,
    client_secret_json: Optional[str] = None,
) -> Credentials:
    """Jeton fourni en chaîne (Lambda) ou en fichier (local), rafraîchi si besoin.

    En local, un ancien token.pickle rangé à côté de token_file est converti une fois en JSON.
    Sans jeton utilisable, lance le parcours OAuth dans le navigateur (local uniquement).
    """
    info = None
    if token_json:
        info = json.loads(token_json)
    elif token_file is not None:
        if not token_file.exists() and (token_file.parent / LEGACY_TOKEN_NAME).exists():
            _write_private(token_file, _load_legacy_pickle(token_file.parent / LEGACY_TOKEN_NAME).to_json())
        if token_file.exists():
            info = json.loads(token_file.read_text(encoding="utf-8"))

    if info is not None:
        creds = Credentials.from_authorized_user_info(info, SCOPES)
        if creds.valid:
            return creds
        if creds.refresh_token:
            creds.refresh(Request())
            if token_file is not None and not token_json:
                _write_private(token_file, creds.to_json())  # le système de fichiers de la Lambda est en lecture seule
            return creds

    if not client_secret_json or token_file is None:
        raise RuntimeError("Aucun jeton Google utilisable (GOOGLE_TOKEN_JSON ou token.json)")
    from google_auth_oauthlib.flow import InstalledAppFlow  # parcours interactif : local uniquement

    flow = InstalledAppFlow.from_client_config(json.loads(client_secret_json), SCOPES)
    creds = flow.run_local_server(port=0)
    _write_private(token_file, creds.to_json())
    return creds


def build_services(creds: Any) -> GoogleServices:
    return GoogleServices(
        drive=build("drive", "v3", credentials=creds, cache_discovery=False),
        docs=build("docs", "v1", credentials=creds, cache_discovery=False),
        gmail=build("gmail", "v1", credentials=creds, cache_discovery=False),
    )


def _load_legacy_pickle(path: Path) -> Credentials:
    import pickle

    with path.open("rb") as legacy:
        return pickle.load(legacy)  # fichier local de confiance, produit par l'ancienne version ; lu une seule fois


def _write_private(path: Path, content: str) -> None:
    """Écrit un fichier lisible par son seul propriétaire (600), même s'il n'existait pas."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(content)
    os.chmod(path, 0o600)
