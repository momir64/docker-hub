import ast
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

BASE = Path(settings.BASE_DIR)
UPPER_LAYERS = {"services", "access", "permissions", "urls", "views", "forms", "signals", "middleware"}
REGISTRY_CLIENT_SIDE = {"exceptions", "client", "mock_client", "http_client"}


def module_name(path):
    parts = list(path.relative_to(BASE).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def source_files():
    for path in sorted((BASE / "apps").rglob("*.py")):
        if "tests" not in path.parts and "migrations" not in path.parts and path.parent != BASE / "apps":
            yield path


def resolve(node, package):
    if not node.level:
        return node.module or ""
    parts = package.split(".")
    parts = parts[: len(parts) - node.level + 1]
    return ".".join(parts + ([node.module] if node.module else []))


def top_level_imports(path):
    package = module_name(path) if path.name == "__init__.py" else module_name(path).rpartition(".")[0]
    names = set()
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = resolve(node, package)
            names.add(module)
            names.update(f"{module}.{alias.name}" for alias in node.names)
    return names


def graph():
    modules = {module_name(path): path for path in source_files()}
    return {name: {n for n in top_level_imports(path) if n in modules and n != name} for name, path in modules.items()}


def find_cycle(edges):
    state = {}

    def visit(node, trail):
        state[node] = "open"
        for nxt in sorted(edges[node]):
            if state.get(nxt) == "open":
                return trail + [node, nxt]
            if nxt not in state:
                found = visit(nxt, trail + [node])
                if found:
                    return found
        state[node] = "done"
        return None

    for node in sorted(edges):
        if node not in state:
            found = visit(node, [])
            if found:
                return found
    return None


def app_of(name):
    return name.split(".")[1]


class ArchitectureTests(SimpleTestCase):
    def test_modules_do_not_import_each_other_in_a_circle(self):
        self.assertIsNone(find_cycle(graph()))

    def test_models_managers_and_enums_do_not_import_upper_layers(self):
        for name, imports in graph().items():
            if name.rpartition(".")[2] in {"models", "managers", "enums"}:
                for target in imports:
                    with self.subTest(module=name, imports=target):
                        self.assertNotIn((target.split(".") + ["", "", ""])[2], UPPER_LAYERS)

    def test_core_imports_no_other_app(self):
        for name, imports in graph().items():
            if app_of(name) == "core":
                for target in imports:
                    with self.subTest(module=name, imports=target):
                        self.assertEqual(app_of(target), "core")

    def test_registry_client_side_imports_no_other_app(self):
        for name, imports in graph().items():
            if app_of(name) == "registry" and name.rpartition(".")[2] in REGISTRY_CLIENT_SIDE:
                for target in imports:
                    with self.subTest(module=name, imports=target):
                        self.assertEqual(app_of(target), "registry")
                        self.assertIn(target.rpartition(".")[2], REGISTRY_CLIENT_SIDE)

    def test_log_query_language_is_plain_python(self):
        for path in source_files():
            if "logquery" in path.parts:
                for name in top_level_imports(path):
                    with self.subTest(module=module_name(path), imports=name):
                        self.assertFalse(name.startswith(("django", "apps")))
