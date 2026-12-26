"""Keeps the backend tidy: which file may use which."""
import ast
import re

from conftest import ROOT


def imports():
    """{module: the modules of this app it uses}, also counting imports inside functions."""
    files = {".".join(f.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__"): f for f in (ROOT / "app").rglob("*.py")}
    uses = {}
    for module, file in files.items():
        uses[module] = set()
        package = module.split(".") if file.name == "__init__.py" else module.split(".")[:-1]
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                start = package[:len(package) - node.level + 1] if node.level else []
                base = ".".join(start + (node.module.split(".") if node.module else []))
                uses[module] |= {m for name in node.names for m in (f"{base}.{name.name}", base) if m in files}
        uses[module] -= {m for m in uses[module] if files[m].name == "__init__.py"}
    return uses


def test_no_circular_imports():
    uses, done = imports(), set()

    def follow(module, path):
        assert module not in path, " -> ".join([*path[path.index(module):], module])
        if module not in done:
            for other in sorted(uses[module]):
                follow(other, [*path, module])
            done.add(module)
    for module in uses:
        follow(module, [])


def test_every_suggestion_can_be_carried_out(app):
    from app.agents import actions, proposals
    assert set(actions.ACTIONS) == set(proposals.PAYLOADS)


def test_layers():
    """core/ is the base, ai/ only builds on core/, and web code stays in api/, main.py and the MCP server."""
    for module, used in imports().items():
        folder = module.split(".")[1] if "." in module else ""
        allowed = {"core": ("app.core.",), "ai": ("app.core.", "app.ai.")}.get(folder)
        if allowed:
            assert all(other.startswith(allowed) for other in used), module
        if folder not in ("api", "main", "mcp_server", ""):
            assert not any(other.startswith("app.api") for other in used), module
            file = ROOT / f"{module.replace('.', '/')}.py"
            assert not file.exists() or not re.search(r"^\s*(?:from|import) (?:fastapi|starlette)", file.read_text(encoding="utf-8"), re.M), module
