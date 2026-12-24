# SPDX-License-Identifier: LicenseRef-CAL-0.5
# Copyright (c) 2026 Kaine.One <kaine.one@tuta.com>

"""Workspace code takes module names from kaine/module_names.py (module-core D3)."""

import ast
import pathlib

import kaine.module_names as module_names
from kaine.workspace.action_selection import (
    OWN_EXTERNAL_SPEECH_SOURCE,
    USER_COMMUNICATION_SOURCE,
)
from kaine.workspace.drive_policy import AFFECT_DRIVE_SOURCE as DRIVE_AFFECT_DRIVE_SOURCE
from kaine.workspace.feedback import (
    LATENT_KEYS,
    PROCESSORS,
    REPORT_TYPES,
    SEQUENCE_SOURCE,
)
from kaine.workspace.planning_proposals import (
    AFFECT_DRIVE_SOURCE as PLANNING_AFFECT_DRIVE_SOURCE,
)
from kaine.workspace.planning_proposals import (
    PLANNING_SOURCE,
)
from kaine.workspace.stimulus_policy import AFFECT_SOURCE

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]

_MODULE_NAME_VALUES = set(module_names.MODULE_NAMES)


def _docstring_constant_ids(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(body, list) or not body:
            continue
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            ids.add(id(first.value))
    return ids


def scan_module_name_literals(source: str) -> list[tuple[int, str]]:
    """Return (lineno, value) for string constants equal to a module name.

    Docstrings are ignored.
    """
    tree = ast.parse(source)
    docstring_ids = _docstring_constant_ids(tree)
    hits: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in docstring_ids:
                continue
            if node.value in _MODULE_NAME_VALUES:
                hits.append((node.lineno, node.value))
    return sorted(hits)


# File -> literal -> reason, for a string that is the same word as a module name but
# does not name a module. None today.
_EXCEPTIONS: dict[str, dict[str, str]] = {}


def test_workspace_constants_keep_their_values():
    assert USER_COMMUNICATION_SOURCE == "audition"
    assert OWN_EXTERNAL_SPEECH_SOURCE == "language"
    assert PLANNING_SOURCE == "planning"
    assert DRIVE_AFFECT_DRIVE_SOURCE == "affect"
    assert PLANNING_AFFECT_DRIVE_SOURCE == "affect"
    assert AFFECT_SOURCE == "affect"
    assert SEQUENCE_SOURCE == "sequence"

    assert PROCESSORS == ("vision", "audition", "interoception")
    assert list(REPORT_TYPES.items()) == [
        ("vision", "vision.report"),
        ("audition", "audition.perception"),
        ("interoception", "interoception.report"),
    ]
    assert list(LATENT_KEYS.items()) == [
        ("vision", "latent"),
        ("audition", "latent"),
        ("interoception", "latent"),
    ]


def test_workspace_spells_no_module_name():
    workspace_dir = REPO_ROOT / "kaine" / "workspace"
    actual: set[tuple[str, str]] = set()
    failures: list[str] = []
    exception_keys = {(rel, value) for rel, values in _EXCEPTIONS.items() for value in values}
    for path in sorted(workspace_dir.rglob("*.py")):
        rel = path.relative_to(REPO_ROOT).as_posix()
        source = path.read_text(encoding="utf-8")
        for lineno, value in scan_module_name_literals(source):
            if (rel, value) in exception_keys:
                actual.add((rel, value))
            else:
                failures.append(f"{rel}:{lineno}: {value!r}")
    missing = exception_keys - actual
    assert not failures, f"unlisted module-name literal(s): {failures}"
    assert not missing, f"listed exception no longer occurs: {sorted(missing)}"


def test_the_scan_catches_a_literal():
    source = 'X = "affect"\n'
    hits = scan_module_name_literals(source)
    assert hits, "scan found nothing on a source holding a module-name literal"
    assert any(value == "affect" for _lineno, value in hits)
