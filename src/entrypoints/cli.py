"""Point d'entrée local : traite les demandes cochées dans Notion."""
from __future__ import annotations

import argparse
import logging
from typing import List, Optional

from src.entrypoints.composition import build_application, zoho_credentials
from src.entrypoints.secrets import config_dir, local_environment, zoho_config_dir
from src.entrypoints.settings import Settings


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Génère baux et quittances, envoie les quittances et les signatures.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--envoi-seulement", action="store_true", help="n'envoyer que les quittances (comportement de la Lambda)"
    )
    mode.add_argument(
        "--signature", action="store_true", help="envoyer en signature les baux cochés (EnvoyerSignature), rien d'autre"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="avec --signature : brouillon Zoho à relire, aucun envoi, Notion inchangé"
    )
    parser.add_argument(
        "--envoi-test", action="store_true", help="avec --signature : envoi de test Zoho (filigrane, sans crédit)"
    )
    args = parser.parse_args(argv)
    if (args.dry_run or args.envoi_test) and not args.signature:
        parser.error("--dry-run et --envoi-test vont avec --signature")
    return args


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")

    directory = config_dir()  # ~/.config/baux-generateur : .env (secrets) et token.json, en 600
    settings = Settings.from_environment(local_environment(directory), token_file=directory / "token.json")
    zoho = zoho_credentials(local_environment(zoho_config_dir())) if args.signature else None
    application = build_application(settings, zoho=zoho, zoho_testing=args.envoi_test)
    report = application.run(sending_only=args.envoi_seulement, signature=args.signature, draft=args.dry_run)

    print(f"{report.processed} bail(s) traité(s), {len(report.errors)} erreur(s)")
    for error in report.errors:
        print(f"  - {error}")
    return 0 if report.ok else 1
