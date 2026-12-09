import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "fastid"


def _find_srp_violations(package_dir: Path = PACKAGE_DIR) -> list[str]:
    violations: list[str] = []
    for py_file in sorted(package_dir.rglob("*.py")):
        rel = py_file.relative_to(ROOT).as_posix()
        is_admin_view = rel.startswith("fastid/admin/views/") and py_file.name not in {
            "__init__.py",
            "base.py",
            "utils.py",
        }
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel)
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name.endswith("Error") and py_file.name != "exceptions.py":
                violations.append(f"{rel}:{node.lineno}: exception class '{node.name}' must live in exceptions.py")
            if isinstance(node, ast.Assign) and py_file.name != "dependencies.py":
                violations.extend(
                    f"{rel}:{node.lineno}: FastAPI dependency '{target.id}' must live in dependencies.py"
                    for target in node.targets
                    if isinstance(target, ast.Name) and target.id.endswith("Dep")
                )
            if is_admin_view and isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                violations.append(
                    f"{rel}:{node.lineno}: helper function '{node.name}' in admin view must live in admin/utils.py"
                )
            if is_admin_view and isinstance(node, ast.ClassDef) and not node.name.endswith(("View", "Admin")):
                violations.append(
                    f"{rel}:{node.lineno}: non-view class '{node.name}' in admin view must live in admin/schemas.py"
                )
    return violations


def test_srp_check_passes() -> None:
    assert _find_srp_violations() == []
