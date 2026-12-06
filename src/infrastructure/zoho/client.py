"""Client HTTP minimal pour l'API Zoho Sign v1 (vérifiée en réel le 2026-12-06, data center EU).

- `POST /api/v1/requests` (multipart : `data` = JSON, `file` répété) crée un brouillon ; Zoho renvoie les
  noms de documents sans l'extension `.pdf` et le nombre de pages de chacun.
- `PUT /api/v1/requests/{id}` (champ de formulaire `data`) pose les champs des signataires.
- `POST /api/v1/requests/{id}/submit` envoie ; `testing=true` (une seule fois, en champ de formulaire)
  envoie un document de test filigrané, sans crédit.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

from src.application.ports import SignatureError

# Codes d'erreur Zoho rencontrés, traduits pour le message d'erreur.
KNOWN_ERRORS = {
    12000: "crédits Zoho Sign épuisés ou offre sans envoi par l'API",
    8024: "vérification par SMS non permise par l'offre Zoho",
}
TOKEN_MARGIN_SECONDS = 60  # renouveler le jeton un peu avant son expiration


class ZohoSignError(SignatureError):
    """Réponse d'erreur de Zoho (HTTP ou `status` différent de `success`)."""


@dataclass(frozen=True)
class ZohoCredentials:
    accounts_url: str  # https://accounts.zoho.eu
    sign_url: str  # https://sign.zoho.eu
    client_id: str = field(repr=False)
    client_secret: str = field(repr=False)
    refresh_token: str = field(repr=False)

    def __post_init__(self) -> None:
        missing = [name for name, value in vars(self).items() if not value]
        if missing:
            raise ValueError(f"Identifiants Zoho Sign incomplets : {', '.join(missing)}")


class ZohoSignClient:
    def __init__(
        self,
        credentials: ZohoCredentials,
        session: Optional[requests.Session] = None,
        timeout: float = 300,  # les diagnostics font plus de 15 Mo
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._credentials = credentials
        self._session = session or requests.Session()
        self._timeout = timeout
        self._clock = clock
        self._token: Optional[str] = None
        self._token_expiry = 0.0

    def create_request(self, request: Dict[str, Any], files: List[Tuple[str, bytes]]) -> Dict[str, Any]:
        """Crée un brouillon avec ses documents (dans l'ordre) ; renvoie `requests` de la réponse."""
        multipart = [("file", (name, content, "application/pdf")) for name, content in files]
        body = self._call("création de l'enveloppe", "POST", "/api/v1/requests",
                          data={"data": json.dumps({"requests": request})}, files=multipart)
        return body["requests"]

    def update_request(self, request_id: str, request: Dict[str, Any]) -> Dict[str, Any]:
        body = self._call("pose des champs", "PUT", f"/api/v1/requests/{request_id}",
                          data={"data": json.dumps({"requests": request})})
        return body["requests"]

    def submit(self, request_id: str, testing: bool = False) -> Dict[str, Any]:
        data = {"testing": "true"} if testing else None
        body = self._call("envoi", "POST", f"/api/v1/requests/{request_id}/submit", data=data)
        return body["requests"]

    def get_request(self, request_id: str) -> Dict[str, Any]:
        return self._call("lecture de l'enveloppe", "GET", f"/api/v1/requests/{request_id}")["requests"]

    def _call(self, label: str, method: str, path: str, **kwargs: Any) -> Dict[str, Any]:
        headers = {"Authorization": f"Zoho-oauthtoken {self._access_token()}"}
        url = self._credentials.sign_url.rstrip("/") + path
        try:
            response = self._session.request(method, url, headers=headers, timeout=self._timeout, **kwargs)
        except requests.RequestException as error:
            raise ZohoSignError(f"Zoho Sign injoignable ({label}) : {error}") from error
        body = _json(response)
        if response.status_code >= 400 or body.get("status") != "success":
            code = body.get("code")
            meaning = KNOWN_ERRORS.get(code) if isinstance(code, int) else None
            detail = f"{body.get('message') or response.text[:200]} (code {code}, HTTP {response.status_code})"
            raise ZohoSignError(f"Zoho Sign, {label} : {meaning + ' - ' if meaning else ''}{detail}")
        return body

    def _access_token(self) -> str:
        if self._token and self._clock() < self._token_expiry:
            return self._token
        c = self._credentials
        try:
            response = self._session.request(
                "POST",
                c.accounts_url.rstrip("/") + "/oauth/v2/token",
                data={"grant_type": "refresh_token", "refresh_token": c.refresh_token,
                      "client_id": c.client_id, "client_secret": c.client_secret},
                timeout=30,
            )
        except requests.RequestException as error:
            raise ZohoSignError(f"Zoho Accounts injoignable : {error}") from error
        body = _json(response)
        token = body.get("access_token")
        if not token:  # le message d'erreur de Zoho ne contient pas de secret, seulement un code
            raise ZohoSignError(f"Jeton Zoho refusé : {body.get('error') or response.status_code}")
        self._token = token
        self._token_expiry = self._clock() + float(body.get("expires_in", 3600)) - TOKEN_MARGIN_SECONDS
        return token


def _json(response: requests.Response) -> Dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}
