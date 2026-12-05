from streamlit.testing.v1 import AppTest


def app(language="zh", missing=False):
    return AppTest.from_string(f'''
from pathlib import Path
import streamlit as st
from portfolio_app.project_dossier_view import render_project_dossiers
language = st.selectbox("Language", ["zh", "en"], index={int(language == "en")}, key="app_language")
render_project_dossiers(Path({"'output/absent-d31-evidence'" if missing else "'.'"}), language=language)
''', default_timeout=30).run()


def test_overview_selects_from_seven_models_and_shows_only_one_detail():
    view = app("en")
    assert not view.exception
    assert any(button.label == 'Reading guide and evidence boundaries' for button in view.button)
    next(button for button in view.button if button.label == 'Reading guide and evidence boundaries').click().run()
    assert not view.exception
    page_text = "\n".join(
        str(item.value)
        for kind in ["caption", "info", "warning", "markdown", "title", "subheader"]
        for item in view.get(kind)
    )
    assert any("personal quantitative research workbench" in item.value for item in view.info)
    assert any("data engineering" in item.value and "research validation" in item.value for item in view.info)
    assert "evidence status differs across historical research projects" in page_text
    assert "Reviewed" in page_text
    assert "Review required" in page_text
    assert "No public evidence" in page_text
    assert len(view.selectbox(key="dossier_project_en").options) == 7
    assert [tab.label for tab in view.tabs] == ["Result summary", "Data and timing", "Methods and engineering work", "Validation design", "Failures, limits, and status", "Public artifacts"]
    cards = [item.proto.body for item in view.get("html") if 'data-project=' in item.proto.body]
    assert len(cards) == 1 and 'data-project="model1"' in cards[0]
    assert view.get("download_button")


def test_language_switch_keeps_selected_project_and_translates_all_sections():
    view = app()
    view.selectbox(key="dossier_project_zh").set_value("model7").run()
    view.selectbox(key="app_language").set_value("en").run()
    assert not view.exception
    assert view.selectbox(key="dossier_project_en").value == "model7"
    assert view.selectbox(key="dossier_project_en").options[-1].startswith("Model 7:")
    view.selectbox(key="dossier_project_en").set_value("model4").run()
    view.selectbox(key="app_language").set_value("zh").run()
    assert view.selectbox(key="dossier_project_zh").value == "model4"
    view.selectbox(key="app_language").set_value("en").run()
    view.selectbox(key="dossier_project_en").set_value("model7").run()
    assert view.tabs[0].label == "Result summary"
    assert view.tabs[-1].label == "Public artifacts"
    text = "\n".join(str(i.value) for kind in ["markdown", "caption", "title", "subheader", "info"] for i in view.get(kind))
    assert "runtime state" in text
    assert "data/output" not in text


def test_missing_bundle_explains_unavailable_results_and_has_no_downloads():
    view = app("en", missing=True)
    assert not view.exception
    assert not view.get("download_button")
    assert any("No reviewed result" in item.value for item in view.markdown)


def test_main_app_showcase_route_and_language_switch(monkeypatch):
    from pathlib import Path
    from portfolio_app.workspace_navigation import default_workspace_state, navigation_query
    from portfolio_app.workspace_router import switch_workspace

    monkeypatch.setenv("PORTFOLIO_MODE", "local")
    monkeypatch.delenv("PORTFOLIO_RESEARCH_EVIDENCE", raising=False)
    root = Path(__file__).resolve().parents[1]
    view = AppTest.from_file(str(root / "portfolio_app" / "local_app.py"), default_timeout=30)
    view.query_params.update(navigation_query(switch_workspace(default_workspace_state(), "showcase")))
    view.run()
    assert not view.exception
    view.selectbox(key="dossier_project_zh").set_value("model7").run()
    view.selectbox(key="app_language").set_value("en").run()
    assert not view.exception
    assert view.selectbox(key="dossier_project_en").value == "model7"
    assert view.tabs[0].label == "Result summary"
