"""Point d'entrée AWS Lambda : envoie les quittances demandées dans Notion.

Secrets (NOTION_API_SECRET, GOOGLE_TOKEN_JSON, MAIL_PERSO) lus dans SSM Parameter Store sous le préfixe
SSM_PREFIX (défaut /baux-generateur/) ; aucun secret dans le zip ni dans les variables de la fonction.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict

from src.entrypoints.composition import build_application
from src.entrypoints.secrets import DEFAULT_SSM_PREFIX, ssm_parameters
from src.entrypoints.settings import Settings

logging.getLogger().setLevel(logging.INFO)  # la Lambda installe déjà un handler vers CloudWatch


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    secrets = ssm_parameters(os.environ.get("SSM_PREFIX", DEFAULT_SSM_PREFIX))
    report = build_application(Settings.from_environment({**os.environ, **secrets})).run(sending_only=True)
    return {
        "statusCode": 200 if report.ok else 500,
        "body": json.dumps({"processed": report.processed, "errors": report.errors}, ensure_ascii=False),
    }
