"""Fronteiras do modular monolith (ADR-001).

Um módulo só pode importar de outro módulo pelos arquivos `public.py` e `events.py`.
Testes e migrations ficam de fora da regra.
"""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULES_DIR = ROOT / "modules"
ALLOWED_ENTRYPOINTS = {"public", "events"}


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.append(node.module)
            names.extend(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def test_modules_only_use_public_contracts_of_other_modules():
    violations: list[str] = []
    for file in MODULES_DIR.rglob("*.py"):
        rel = file.relative_to(MODULES_DIR).parts
        if "tests" in rel or "migrations" in rel:
            continue  # testes podem inspecionar internals; migrations são geradas
        own = rel[0]
        for name in _imports(file):
            parts = name.split(".")
            if len(parts) < 3 or parts[0] != "modules" or parts[1] == own:
                continue
            if parts[2] not in ALLOWED_ENTRYPOINTS:
                violations.append(f"{file.relative_to(ROOT)} -> {name}")
    assert not violations, "Importações proibidas entre módulos:\n" + "\n".join(violations)


def test_every_module_exposes_contract_files():
    for module in sorted(
        p for p in MODULES_DIR.iterdir() if p.is_dir() and p.name != "__pycache__"
    ):
        assert (module / "public.py").exists(), module.name
        assert (module / "events.py").exists(), module.name
