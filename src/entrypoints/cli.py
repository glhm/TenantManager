"""Point d'entrée local : traite toutes les demandes cochées dans Notion."""
from __future__ import annotations

import argparse
import logging
from typing import List, Optional

from src.entrypoints.composition import build_application
from src.entrypoints.secrets import config_dir, local_environment
from src.entrypoints.settings import Settings


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Génère baux et quittances, envoie les quittances demandées.")
    parser.add_argument(
        "--envoi-seulement", action="store_true", help="n'envoyer que les quittances (comportement de la Lambda)"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")

    directory = config_dir()  # ~/.config/baux-generateur : .env (secrets) et token.json, en 600
    settings = Settings.from_environment(local_environment(directory), token_file=directory / "token.json")
    report = build_application(settings).run(sending_only=args.envoi_seulement)

    print(f"{report.processed} bail(s) traité(s), {len(report.errors)} erreur(s)")
    for error in report.errors:
        print(f"  - {error}")
    return 0 if report.ok else 1
