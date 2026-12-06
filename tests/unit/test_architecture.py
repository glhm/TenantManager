"""La règle de dépendance, vérifiée automatiquement : les imports pointent vers l'intérieur."""
import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"

FORBIDDEN = {
    "domain": ("src.application", "src.infrastructure", "src.entrypoints", "src.conf"),
    "application": ("src.infrastructure", "src.entrypoints", "src.conf"),
    "infrastructure": ("src.entrypoints", "src.conf"),
}


def imports_of(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            yield node.module
        elif isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)


@pytest.mark.parametrize("layer", sorted(FORBIDDEN))
def test_layer_does_not_depend_on_outer_layers(layer):
    violations = [
        f"{path.relative_to(SRC)} importe {module}"
        for path in (SRC / layer).rglob("*.py")
        for module in imports_of(path)
        if module.startswith(FORBIDDEN[layer])
    ]
    assert violations == []


INFRASTRUCTURE_MAY_USE = ("src.application.ports", "src.application.messages")


def imported_names(path: Path):
    """Modules importés, y compris la forme « from src.application import generate_documents »."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            yield node.module
            yield from (f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)


def test_infrastructure_only_implements_ports_and_never_calls_a_use_case():
    """L'application appelle l'infrastructure via ses ports ; l'infrastructure n'appelle jamais l'application."""
    violations = [
        f"{path.relative_to(SRC)} importe {module}"
        for path in (SRC / "infrastructure").rglob("*.py")
        for module in imported_names(path)
        if module.startswith("src.application.") and not module.startswith(INFRASTRUCTURE_MAY_USE)
    ]
    assert violations == []


def test_domain_has_no_third_party_dependency_but_num2words():
    # num2words : montants « en toutes lettres », règle métier (art. 2297 C. civ.), choix de Guilhem
    # (2026-12-06) plutôt qu'une conversion réécrite.
    allowed_roots = {"src", "__future__", "abc", "calendar", "dataclasses", "datetime", "decimal", "enum",
                     "fractions", "re", "textwrap", "typing", "num2words"}
    third_party = {
        module
        for path in (SRC / "domain").rglob("*.py")
        for module in imports_of(path)
        if module.split(".")[0] not in allowed_roots
    }
    assert third_party == set()
