"""Selection widgets must never become a second text search field."""
import ast
from pathlib import Path


def test_all_native_selection_controls_are_readonly():
    failures = []
    for root in ('portfolio_app', 'public_workbench'):
        for path in Path(root).glob('*.py'):
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {'selectbox', 'multiselect'}:
                    if not any(k.arg == 'filter_mode' and isinstance(k.value, ast.Constant) and k.value.value is None for k in node.keywords):
                        failures.append(f'{path}:{node.lineno}')
    assert not failures, '\n'.join(failures)


def test_explanations_do_not_use_popover_controls():
    failures = []
    for root in ('portfolio_app', 'public_workbench'):
        for path in Path(root).glob('*.py'):
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'popover':
                    label = ast.literal_eval(node.args[0])
                    if label not in {'指标与图层', '研究日期设置'}:
                        failures.append(f'{path}:{node.lineno} {label}')
    assert not failures, '\n'.join(failures)
