from pathlib import Path
import shutil

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def app(root=ROOT, language="zh"):
    return AppTest.from_string(f'''
from pathlib import Path
import streamlit as st
from portfolio_app.project_dossier_view import render_project_dossiers
language = st.selectbox("Language", ["zh", "en"], index={int(language == "en")}, key="app_language")
render_project_dossiers(Path({str(root)!r}), language=language)
''', default_timeout=30).run()


def all_text(view):
    return "\n".join(str(item.value) for kind in ["markdown", "caption", "info", "warning"] for item in view.get(kind))


def test_methods_explain_the_selected_models_actual_pipeline():
    view = app()
    assert not view.exception
    text = '\n'.join(item.proto.body for item in view.get('html'))
    assert 'LSTM' in text and '候选与持仓' in text and '执行与退出' in text
    view.selectbox(key="dossier_project_zh").set_value("model5").run()
    view.selectbox(key="app_language").set_value("en").run()
    text = '\n'.join(item.proto.body for item in view.get('html'))
    assert not view.exception and 'Identify announcements' in text
    assert 'PEAD' in text and 'Holding' in text


def test_artifacts_show_local_only_license_version_and_registered_download():
    view = app(language="en")
    assert not view.exception
    text = all_text(view)
    assert "not authorized for GitHub publication" in text
    assert "sha256:" in text and "2026-11-01" in text
    assert "Original research version is not disclosed" in text
    assert any(button.proto.label == "Download Public summary" for button in view.get("download_button"))


def test_changed_file_has_visible_reason_and_no_download(tmp_path):
    folder = tmp_path / "public_evidence"
    folder.mkdir()
    source = ROOT / "public_evidence/model1_summary.csv"
    shutil.copyfile(source, folder / source.name)
    with (folder / source.name).open("ab") as handle:
        handle.write(b"\n")
    view = app(tmp_path, "en")
    assert not view.exception and not view.get("download_button")
    assert "File differs from the registered review" in all_text(view)
