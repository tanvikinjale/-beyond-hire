"""Keeps the backend tidy: which file may use which."""
import ast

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
