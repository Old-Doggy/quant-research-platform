import pytest
from portfolio_app.model_explanations import model_explanation


@pytest.mark.parametrize('language',['zh','en'])
def test_every_model_has_specific_inputs_timing_pipeline_and_validation(language):
    views=[model_explanation(f'model{i}',language=language) for i in range(1,8)]
    for view in views:
        assert len(view['data'])>=3 and len(view['steps'])==4
        assert len(view['validation'])>=3 and view['timing'] and view['sources']
        assert all(len(body)>35 for _,body in view['data']+view['validation'])
    assert len({v['steps'][1][1] for v in views})==7
    assert 'LSTM' in str(views[0]) and 'GRU' in str(views[5]) and 'softmax' in str(views[5])
    assert 'PEAD' in str(views[4])


def test_unknown_model_is_rejected():
    with pytest.raises(ValueError):model_explanation('model8')


def test_all_seven_models_render_specific_explanations_in_every_tab():
    from streamlit.testing.v1 import AppTest
    view = AppTest.from_string('''
from portfolio_app.project_dossier_view import render_project_dossiers
render_project_dossiers('.')
''', default_timeout=30).run()
    for i in range(1, 8):
        model = f'model{i}'
        view.selectbox(key='dossier_project_zh').set_value(model).run()
        assert not view.exception
        sections = [item.proto.body for item in view.get('html') if 'data-model-notes=' in item.proto.body]
        assert len(sections) == 3
        assert all(f'data-model-notes="{model}"' in body for body in sections)
        assert model_explanation(model)['steps'][1][0] in ''.join(sections)
