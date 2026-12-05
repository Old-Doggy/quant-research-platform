from pathlib import Path
import shutil

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def app(root=ROOT, *, mode="local", language="zh"):
    return AppTest.from_string(f'''
from pathlib import Path
import streamlit as st
from portfolio_app.showcase_workspace import render_showcase_workspace
language = st.selectbox("Language", ["zh", "en"], index={int(language == "en")}, key="app_language")
render_showcase_workspace(Path({str(root)!r}), language=language, mode={mode!r})
''', default_timeout=30).run()


def page_text(view):
    return "\n".join(str(item.value) for kind in ["markdown", "caption", "info", "warning", "error"] for item in view.get(kind))


@pytest.mark.parametrize("mode", ["public", "unsupported"])
def test_nonlocal_entry_does_not_read_evidence_or_render_downloads(monkeypatch, mode):
    def forbidden(*args, **kwargs):
        raise AssertionError("Evidence read from nonlocal route")
    monkeypatch.setattr("portfolio_app.project_dossier_view.build_project_dossiers", forbidden)
    view = app(mode=mode, language="en")
    assert not view.exception
    assert not view.get("download_button") and not view.metric
    assert "local research entry" in page_text(view)


@pytest.mark.parametrize("language", ["zh", "en"])
def test_boundary_covers_visible_pending_private_and_unavailable_assets(language):
    view = app(language=language)
    assert not view.exception
    label = '浏览范围与导出限制' if language == 'zh' else 'Browsing and export boundaries'
    next(button for button in view.button if button.label == label).click().run()
    text = page_text(view)
    for token in (["本地可浏览", "暂不发布", "保持私有", "曲线口径", "来源"] if language == "zh" else
                  ["Available locally", "Excluded from publication", "Kept private", "daily curves", "complete audits"]):
        assert token in text
    assert len(view.selectbox(key=f"dossier_project_{language}").options) == 7


@pytest.mark.parametrize("corrupt", [False, True])
def test_changed_or_malformed_summary_blocks_render_before_parse(tmp_path, corrupt):
    folder = tmp_path / "public_evidence"
    folder.mkdir()
    shutil.copyfile(ROOT / "public_evidence/model1_summary.csv", folder / "model1_summary.csv")
    with (folder / "model1_summary.csv").open("ab") as handle:
        handle.write(b'\n"unterminated,secret' if corrupt else b"\n")
    view = app(tmp_path, language="en")
    assert not view.exception and not view.get("download_button") and not view.metric
    assert "review required before display" in page_text(view)
    assert "secret" not in page_text(view)


def test_project_and_evidence_choices_survive_workspace_return(monkeypatch):
    from portfolio_app.workspace_navigation import default_workspace_state, navigation_query
    from portfolio_app.workspace_router import switch_workspace

    monkeypatch.setenv("PORTFOLIO_MODE", "local")
    monkeypatch.setenv("PORTFOLIO_RESEARCH_EVIDENCE", "private_raw")
    view = AppTest.from_file(str(ROOT / "portfolio_app/local_app.py"), default_timeout=40)
    route = default_workspace_state()
    view.query_params.update(navigation_query(switch_workspace(route, "showcase")))
    view.run()
    view.selectbox(key="dossier_project_zh").set_value("model7").run()
    view.selectbox(key="evidence_layer_model7_zh").set_value("runtime_state").run()
    view.query_params.clear()
    view.query_params.update(navigation_query(switch_workspace(route, "experiments")))
    view.run()
    assert not view.exception
    view.query_params.clear()
    view.query_params.update(navigation_query(switch_workspace(route, "showcase")))
    view.run()
    assert not view.exception
    assert view.selectbox(key="dossier_project_zh").value == "model7"
    assert view.selectbox(key="evidence_layer_model7_zh").value == "runtime_state"
    assert not view.metric
    assert not any(term in page_text(view) for term in ["data/output", "目标仓位", "account_id"])


def test_all_seven_projects_have_six_sections_and_only_registered_downloads():
    from portfolio_app.project_artifact_registry import list_project_artifacts
    view = app(language="en")
    for i in range(1, 8):
        view.selectbox(key="dossier_project_en").set_value(f"model{i}").run()
        assert not view.exception
        assert len(view.tabs) == 6
        assert len(view.get("download_button")) == len(list_project_artifacts(ROOT, f"model{i}"))
        notes = [item.proto.body for item in view.get('html') if 'data-model-notes=' in item.proto.body]
        assert len(notes) == 3 and all(f'data-model-notes="model{i}"' in body for body in notes)
    view.selectbox(key="evidence_layer_model7_en").set_value("runtime_state").run()
    assert not view.metric


def test_missing_bundle_stays_browsable_without_fabricated_results(tmp_path):
    view = app(tmp_path, language="en")
    assert not view.exception and not view.get("download_button")
    assert len(view.selectbox(key="dossier_project_en").options) == 7
    assert "No reviewed result" in page_text(view)


def test_public_app_route_cannot_be_changed_by_showcase_query(monkeypatch):
    monkeypatch.setenv("PORTFOLIO_MODE", "public")
    view = AppTest.from_file(str(ROOT / "portfolio_app/app.py"), default_timeout=30)
    view.query_params.update({"workspace": "showcase"})
    view.run()
    assert not view.exception and not view.get("download_button")
    assert not any("dossier_project" in str(widget.key) for widget in view.selectbox)
    assert "Historical" not in page_text(view)
