"""Points d'entrée historiques, conservés pour ne rien changer au lancement :

- en local : ``python main.py`` (ou ``python main.py --envoi-seulement``) ;
- sur AWS : le handler configuré ``main.lambda_handler``.
"""
from src.entrypoints.cli import main
from src.entrypoints.lambda_handler import handler as lambda_handler

__all__ = ["lambda_handler", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
