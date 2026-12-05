from __future__ import annotations

import ast
import os
from pathlib import Path
import subprocess
import sys

import pytest

from portfolio_app.capability_mode import (
    CapabilityMode,
    InvalidCapabilityMode,
    capabilities_for,
    resolve_capability_mode,
)


ROOT = Path(__file__).resolve().parents[1]


def test_mode_defaults_to_public_and_has_no_local_capabilities(monkeypatch):
    monkeypatch.delenv("PORTFOLIO_MODE", raising=False)

    mode = resolve_capability_mode()
    capabilities = capabilities_for(mode)

    assert mode is CapabilityMode.PUBLIC
    assert capabilities.can_read_local_market is False
    assert capabilities.can_load_private_workspace is False
    assert capabilities.can_display_private_evidence is False


def test_local_mode_requires_explicit_environment_value(monkeypatch):
    monkeypatch.setenv("PORTFOLIO_MODE", " local ")

    mode = resolve_capability_mode()
    capabilities = capabilities_for(mode)

    assert mode is CapabilityMode.LOCAL
    assert capabilities.can_read_local_market is True
    assert capabilities.can_load_private_workspace is True
    assert capabilities.can_display_private_evidence is True


@pytest.mark.parametrize("value", ["", "demo", "private", "LOCAL_MODE", "public/local"])
def test_invalid_mode_fails_closed(monkeypatch, value):
    monkeypatch.setenv("PORTFOLIO_MODE", value)

    with pytest.raises(InvalidCapabilityMode):
        resolve_capability_mode()


def test_only_public_and_local_modes_are_routable():
    assert {mode.value for mode in CapabilityMode} == {"public", "local"}
    assert capabilities_for(CapabilityMode.PUBLIC).public_only is True
    assert capabilities_for(CapabilityMode.LOCAL).public_only is False


def test_public_entrypoint_has_no_static_private_module_import():
    tree = ast.parse((ROOT / "portfolio_app" / "app.py").read_text(encoding="utf-8"))
    imported_modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.append(node.module)

    assert "portfolio_app.local_app" not in imported_modules
    assert "local_app" not in imported_modules


def test_public_entrypoint_does_not_read_local_data_root_directly():
    source = (ROOT / "portfolio_app" / "app.py").read_text(encoding="utf-8")
    assert "PORTFOLIO_DATA_ROOT" not in source


def test_private_module_refuses_direct_public_execution():
    environment = os.environ.copy()
    environment["PORTFOLIO_MODE"] = "public"
    result = subprocess.run(
        [sys.executable, "-m", "portfolio_app.local_app"],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "PORTFOLIO_MODE=local" in result.stderr


def test_importing_local_helpers_in_public_mode_does_not_enable_local_access():
    environment = os.environ.copy()
    environment["PORTFOLIO_MODE"] = "public"
    environment["PORTFOLIO_DATA_ROOT"] = "D:/should-not-be-read"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from portfolio_app import local_app; "
            "print(local_app.CAPABILITIES.can_read_local_market); "
            "print(local_app.DEFAULT_DATA_ROOT)",
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "False" in result.stdout
    assert "should-not-be-read" not in result.stdout
