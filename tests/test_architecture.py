"""Architecture fitness tests enforcing inward dependency direction."""

import ast
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parent.parent / "src" / "agentic_platform"


def _imported_modules(file_path: Path) -> set[str]:
    tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    return imports


def test_core_has_no_adapter_or_domain_imports() -> None:
    forbidden_prefixes = (
        "fastapi",
        "mcp",
        "agentic_platform.tools",
        "agentic_platform.workflows",
        "agentic_platform.mcp",
        "agentic_platform.main",
    )
    for py_file in (SRC_ROOT / "core").glob("*.py"):
        for mod in _imported_modules(py_file):
            assert not mod.startswith(forbidden_prefixes), (
                f"{py_file.name} violates core boundary by importing '{mod}'"
            )


def test_tools_and_workflows_have_no_transport_imports() -> None:
    forbidden_prefixes = ("fastapi", "mcp", "agentic_platform.mcp", "agentic_platform.main")
    for folder in ("tools", "workflows"):
        for py_file in (SRC_ROOT / folder).glob("*.py"):
            for mod in _imported_modules(py_file):
                assert not mod.startswith(forbidden_prefixes), (
                    f"{folder}/{py_file.name} violates Hexagonal boundary by importing '{mod}'"
                )
