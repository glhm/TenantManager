"""Chargement du jeton Google : JSON en chaîne (Lambda), fichier JSON (local), migration de l'ancien pickle.

Toutes les valeurs sont fictives ; aucun appel réseau (le rafraîchissement est simulé).
"""
import json
import pickle
import stat
from datetime import datetime, timedelta, timezone

import pytest
from google.oauth2.credentials import Credentials

from src.infrastructure.google import auth


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)  # google-auth attend une date UTC naïve


def fake_credentials(expired=False):
    expiry = utc_now() + (timedelta(hours=-1) if expired else timedelta(hours=1))
    return Credentials(
        token="acces-fictif",
        refresh_token="rafraichissement-fictif",
        token_uri="https://oauth2.googleapis.com/token",
        client_id="client-fictif",
        client_secret="secret-client-fictif",
        scopes=auth.SCOPES,
        expiry=expiry,
    )


@pytest.fixture
def no_network_refresh(monkeypatch):
    calls = []

    def refresh(self, request):
        calls.append(request)
        self.token = "acces-rafraichi"
        self.expiry = utc_now() + timedelta(hours=1)

    monkeypatch.setattr(Credentials, "refresh", refresh)
    return calls


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_legacy_pickle_is_converted_once_to_a_private_json_file(tmp_path):
    (tmp_path / "token.pickle").write_bytes(pickle.dumps(fake_credentials()))
    token_file = tmp_path / "token.json"

    creds = auth.load_credentials(token_file=token_file)

    assert creds.valid and creds.refresh_token == "rafraichissement-fictif"
    assert json.loads(token_file.read_text())["refresh_token"] == "rafraichissement-fictif"
    assert mode(token_file) == 0o600
    assert (tmp_path / "token.pickle").exists()  # l'ancien fichier n'est jamais supprimé automatiquement


def test_json_string_from_ssm_is_used_as_is(no_network_refresh):
    creds = auth.load_credentials(token_json=fake_credentials().to_json())
    assert creds.valid and no_network_refresh == []


def test_expired_local_token_is_refreshed_and_saved(tmp_path, no_network_refresh):
    token_file = tmp_path / "token.json"
    token_file.write_text(fake_credentials(expired=True).to_json())

    creds = auth.load_credentials(token_file=token_file)

    assert creds.token == "acces-rafraichi" and len(no_network_refresh) == 1
    assert json.loads(token_file.read_text())["token"] == "acces-rafraichi"
    assert mode(token_file) == 0o600


def test_expired_token_from_ssm_is_refreshed_in_memory_only(tmp_path, no_network_refresh):
    token_file = tmp_path / "token.json"
    creds = auth.load_credentials(token_json=fake_credentials(expired=True).to_json(), token_file=token_file)
    assert creds.token == "acces-rafraichi"
    assert not token_file.exists()


def test_without_any_token_the_error_is_explicit(tmp_path):
    with pytest.raises(RuntimeError, match="Aucun jeton Google utilisable"):
        auth.load_credentials(token_file=tmp_path / "token.json")
