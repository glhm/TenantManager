"""Construit le zip de la Lambda (code + dépendances Linux), sans rien déployer.

    python scripts/build_lambda_zip.py [--python-version 3.12]

Le zip ne contient aucun secret : la Lambda lit NOTION_API_SECRET, GOOGLE_TOKEN_JSON et MAIL_PERSO
dans SSM Parameter Store (voir le README).

Fonctionne sous Windows comme sous Linux : les dépendances sont téléchargées pour la plateforme de la
Lambda (manylinux x86_64), pas pour la machine qui construit. Le zip produit (dist/lambda.zip) se
déploie ensuite avec la console AWS ou `aws lambda update-function-code`. Le handler reste
`main.lambda_handler`.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--python-version", default="3.12", help="runtime Python de la Lambda")
    args = parser.parse_args()

    build = ROOT / "build" / "lambda"
    shutil.rmtree(build, ignore_errors=True)
    build.mkdir(parents=True)
    subprocess.run(
        [
            sys.executable, "-m", "pip", "install", "--quiet",
            "-r", str(ROOT / "requirements.txt"),
            "--target", str(build),
            "--platform", "manylinux2014_x86_64",
            "--implementation", "cp",
            "--python-version", args.python_version,
            "--only-binary=:all:",
        ],
        check=True,
    )

    output = ROOT / "dist" / "lambda.zip"
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in build.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(build))
        for path in (ROOT / "src").rglob("*.py"):
            archive.write(path, path.relative_to(ROOT))
        archive.write(ROOT / "main.py", "main.py")
    print(f"Zip prêt : {output} ({output.stat().st_size // 1024} Ko)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
