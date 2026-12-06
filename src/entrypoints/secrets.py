"""Sources des secrets : fichier .env local (CLI) ou AWS SSM Parameter Store (Lambda).

Le programme lit ses secrets lui-même ; ils ne sont jamais affichés ni journalisés.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Mapping

DEFAULT_CONFIG_DIR = "~/.config/baux-generateur"
DEFAULT_SSM_PREFIX = "/baux-generateur/"
DEFAULT_ZOHO_CONFIG_DIR = "~/.config/zoho-sign"  # partagé avec le projet sign : pas de copie des secrets


def config_dir(environ: Mapping[str, str] = os.environ) -> Path:
    return Path(environ.get("BAUX_CONFIG_DIR", DEFAULT_CONFIG_DIR)).expanduser()


def zoho_config_dir(environ: Mapping[str, str] = os.environ) -> Path:
    return Path(environ.get("ZOHO_SIGN_CONFIG_DIR", DEFAULT_ZOHO_CONFIG_DIR)).expanduser()


def read_env_file(path: Path) -> Dict[str, str]:
    """Une variable par ligne (CLE=valeur) ; lignes vides et commentaires ignorés ; guillemets retirés."""
    values: Dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip().removeprefix("export ").strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key] = value
    return values


def local_environment(directory: Path, environ: Mapping[str, str] = os.environ) -> Dict[str, str]:
    """Variables du .env local ; une variable déjà définie dans l'environnement garde la priorité."""
    return {**read_env_file(directory / ".env"), **environ}


def ssm_parameters(prefix: str = DEFAULT_SSM_PREFIX, client: Any = None) -> Dict[str, str]:
    """Paramètres rangés sous un préfixe SSM, déchiffrés : /baux-generateur/NOM → {"NOM": valeur}."""
    if client is None:
        import boto3  # fourni par le runtime Lambda ; inutile (et absent) en local

        client = boto3.client("ssm")
    values: Dict[str, str] = {}
    request: Dict[str, Any] = {"Path": prefix, "WithDecryption": True}
    while True:
        page = client.get_parameters_by_path(**request)
        for parameter in page.get("Parameters", []):
            values[parameter["Name"].rsplit("/", 1)[-1]] = parameter["Value"]
        if not page.get("NextToken"):
            return values
        request["NextToken"] = page["NextToken"]
