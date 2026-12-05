import os

import pytest

from tests.evidence_fixture import evidence_root


@pytest.fixture(scope="session", autouse=True)
def configure_evidence_root():
    with pytest.MonkeyPatch.context() as patch:
        # The non-fixture release gate exercises the real bundle.
        if os.environ.get("WEB_RELEASE_REAL") != "1" and not os.environ.get("PORTFOLIO_EVIDENCE_ROOT"):
            patch.setenv("PORTFOLIO_EVIDENCE_ROOT", str(evidence_root()))
        yield
