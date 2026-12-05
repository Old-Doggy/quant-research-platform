from streamlit.testing.v1 import AppTest


def app(language="zh", missing=False):
    return AppTest.from_string(f'''
from pathlib import Path
import streamlit as st
from portfolio_app.project_dossier_view import render_project_dossiers
language = st.selectbox("Language", ["zh", "en"], index={int(language == "en")}, key="app_language")
render_project_dossiers(Path({"'output/absent-d31-evidence'" if missing else "'.'"}), language=language)
''', default_timeout=30).run()


def test_filter_keeps_review_projects_and_selected_status_visible():
    view = app()
    assert not view.exception
    view.selectbox(key="dossier_status_zh").set_value("review_required").run()
    cards = [item.proto.body for item in view.get("html") if 'data-project=' in item.proto.body]
    assert len(cards) == 1 and 'data-project="model2"' in cards[0] and '研究验收未通过' in cards[0]
    assert len(view.selectbox(key="dossier_project_zh").options) == 2
    assert view.selectbox(key="dossier_project_zh").value == "model2"


def test_runtime_view_has_no_metric_or_curve_and_survives_language_change():
    view = app()
    view.selectbox(key="dossier_project_zh").set_value("model7").run()
    view.selectbox(key="evidence_layer_model7_zh").set_value("runtime_state").run()
    assert not view.exception and not view.metric
    assert any("无历史收益证据" in item.value for item in view.info)
    view.selectbox(key="app_language").set_value("en").run()
    assert view.selectbox(key="evidence_layer_model7_en").value == "runtime_state"
    assert not view.metric
    view.segmented_control(key="evidence_page_model7_en").set_value("curve").run()
    assert not view.get("plotly_chart")
    assert any("No daily record" in item.value for item in view.info)


def test_cost_comparison_requires_compatible_evidence():
    view = app("en")
    view.segmented_control(key="evidence_page_model1_en").set_value("cost").run()
    assert not view.exception and len(view.get("plotly_chart")) == 1
    assert len(view.dataframe[0].value) == 2
    view.selectbox(key="dossier_project_en").set_value("model7").run()
    view.segmented_control(key="evidence_page_model7_en").set_value("cost").run()
    assert not view.get("plotly_chart")
    assert any("cannot be compared" in item.value for item in view.info)


def test_annual_plot_retains_negative_year_and_marks_partial_year():
    view = app("en")
    view.selectbox(key="dossier_project_en").set_value("model3").run()
    view.segmented_control(key="evidence_page_model3_en").set_value("annual").run()
    assert not view.exception and view.get("plotly_chart")
    table = view.dataframe[0].value
    assert len(table) == 5 and "-6.41%" in table["Annual return"].tolist()
    assert "Incomplete" in table["Coverage"].tolist()
    view.selectbox(key="evidence_year_model3_en").set_value("2026").run()
    assert len(view.dataframe[0].value) == 1
    assert any("2026-04-30" in item.value for item in view.warning)


def test_empty_filter_and_missing_evidence_have_explicit_empty_states():
    view = app()
    view.selectbox(key="dossier_status_zh").set_value("unavailable").run()
    assert not view.exception
    assert any("没有符合" in item.value for item in view.info)
    assert not any('data-project=' in item.proto.body for item in view.get("html"))
    missing = app("en", missing=True)
    assert not missing.exception and not missing.metric and not missing.get("plotly_chart")
    assert any("No reviewed result" in item.value for item in missing.markdown)
