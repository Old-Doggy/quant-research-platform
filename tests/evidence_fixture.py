"""Test-only registration for the synthetic showcase bundle."""

from pathlib import Path

import pytest

from portfolio_app import project_artifact_registry


# Pin the reviewed fixture bytes so tests still exercise artifact verification.
_FIXTURE_DIGESTS = {
    "model1_summary": "4afc9b407bb52daed9fc1dfb9db4f73e499f6080a233ee0e761445786132c37b",
    "model2_summary": "9f292cd6258c11e56e69efe246aefd8d6b60cc214dc4a36ef91cbd18a37ea7dc",
    "model3_summary": "2b487142c7b2e84ad2477d79f76c4bd739b9cd2d7d8eac4b157db5ec254a35d0",
    "model3_annual_oos": "38385b97fce54390a27032b9d233e1985a7ad71bacadf2c4270c3fe32c078942",
    "model4_summary": "bf2f9d0a4a01e2a420f4267ee1308b93af309bf1242fb68d4ae737826c57f73e",
    "model5_summary": "7b34c33b96bd3b1ab0cda41b5e78f1fd9eb9e4dda54d4c0efafba76b2d0449eb",
    "model6_summary": "de29c0a4a86d798aa0d34a2ad1aed8379490dcec6da104ade304638701d21a2c",
    "model7_summary": "b8ba8efe9574621000e1c0cfdfd11a92f381aa1db1cdcd4e1b9d25a3976ae2ab",
}


def evidence_root() -> Path:
    return Path(__file__).resolve().parent / "fixtures" / "evidence_root"


def register_fixture_artifacts(monkeypatch: pytest.MonkeyPatch) -> None:
    from api.routers.showcase import evidence_root as api_evidence_root

    if api_evidence_root().resolve() == evidence_root():
        monkeypatch.setattr(project_artifact_registry, "_DIGESTS", _FIXTURE_DIGESTS)


@pytest.fixture
def client_with_evidence(monkeypatch):
    from fastapi.testclient import TestClient

    from api.main import app
    from api.routers.showcase import evidence_root as api_evidence_root

    root = api_evidence_root()
    register_fixture_artifacts(monkeypatch)
    monkeypatch.setitem(app.dependency_overrides, api_evidence_root, lambda: root)
    return TestClient(app)


def create_fixture_app():
    """Start the browser gate with the same fixed digests as pytest."""
    from api.main import app
    from api.routers.showcase import evidence_root as api_evidence_root

    if api_evidence_root().resolve() != evidence_root():
        raise RuntimeError("The fixture API requires the synthetic evidence root")
    register_fixture_artifacts(pytest.MonkeyPatch())
    return app
