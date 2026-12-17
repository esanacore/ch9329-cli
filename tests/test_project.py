"""Checks that the documents and the demo still match the code."""

import ast
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "scripts"))

import build_demo
import doctor

PACKAGE = ROOT / "ch9329_cli"
# Run as "python -m ch9329_cli"; it only starts the CLI.
NOT_LAYERS = {"__init__", "__main__"}


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def imports(module):
    """Return every module that a file of the package imports, in full."""
    found = set()
    for node in ast.walk(ast.parse((PACKAGE / f"{module}.py").read_text("utf-8"))):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "use absolute imports, so that this check sees them"
            if node.module == "ch9329_cli":
                found |= {f"ch9329_cli.{alias.name}" for alias in node.names}
            else:
                found.add(node.module)
    return found


def test_modules_import_only_what_the_architecture_allows():
    section = (
        read("docs/ARCHITECTURE.md").split("## Module Layers")[1].split("\n## ")[0]
    )
    allowed = {
        name: set(re.findall(r"`(\w+)`", others))
        for name, others in re.findall(
            r"^\| `(\w+)` \| (.*) \|$", section, re.MULTILINE
        )
    }
    assert set(allowed) == {path.stem for path in PACKAGE.glob("*.py")} - NOT_LAYERS
    for module, others in allowed.items():
        used = {name.split(".")[1] for name in imports(module) if "ch9329_cli." in name}
        assert used <= others, module
        assert "ch9329_cli" not in imports(module), (
            "name the module, so this check sees it"
        )


@pytest.mark.parametrize("module", ["protocol", "keymap"])
def test_the_pure_modules_do_no_input_or_output(module):
    assert imports(module) <= {"collections.abc", "dataclasses", "string"}
    assert not re.search(r"\b(open|print|input)\(", read(f"ch9329_cli/{module}.py"))


def test_the_traceability_table_names_real_tests():
    named = set(re.findall(r"`(test_\w+)`", read("docs/REQUIREMENTS_TRACEABILITY.md")))
    real = set()
    for path in (ROOT / "tests").glob("test_*.py"):
        real |= set(
            re.findall(r"^def (test_\w+)", path.read_text("utf-8"), re.MULTILINE)
        )
    assert named and named <= real, named - real


def test_the_demo_shows_what_the_tool_does_now():
    """If this fails, run: python scripts/build_demo.py"""
    assert build_demo.build() == read("demo.html")


def test_the_version_is_the_same_everywhere():
    version = read("VERSION").strip()
    for path in ("README.md", "wiki/Home.md", "docs/drawings/plate.svg"):
        assert set(re.findall(r"version (?:is )?(\d+\.\d+\.\d+)", read(path))) == {
            version
        }


def test_doctor_finds_nothing_wrong_when_all_is_there(tmp_path):
    (tmp_path / "constitution").mkdir()
    (tmp_path / "constitution" / "VERSION").touch()
    assert doctor.find_problems((3, 10), {"string": "fix"}, tmp_path) == []


def test_doctor_names_each_missing_thing(tmp_path):
    problems = doctor.find_problems((3, 9), {"no_such_module": "Do this."}, tmp_path)
    assert len(problems) == 3
    assert "3.10" in problems[0]
    assert problems[1] == "no_such_module is missing. Do this."
    assert "submodule" in problems[2]
