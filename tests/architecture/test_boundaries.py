import ast
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).parents[2] / "src" / "sg_cats"


def test_core_imports():
    for layer in ("shared", "domains", "application"):
        for file in (ROOT / layer).rglob("*.py"):
            package = ".".join(file.relative_to(ROOT.parent).parts[:-1])
            for node in ast.walk(ast.parse(file.read_text("utf8"))):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    base = importlib.util.resolve_name("."*node.level + (node.module or ""), package)
                    names = [base + "." + a.name for a in node.names]
                else:
                    continue
                for name in names:
                    root = name.split(".")[0]
                    assert root in sys.stdlib_module_names or name.startswith(
                        ("sg_cats.domains.", "sg_cats.application.", "sg_cats.shared.")), (file, name)
                    if layer == "domains":
                        assert not name.startswith("sg_cats.application.")
                    if "intelligence" in file.parts:
                        assert not {"review","approvals","exports","authority"} & set(name.split("."))
