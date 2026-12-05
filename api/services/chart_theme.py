"""Presentation defaults for Plotly figures served by the web API."""

import math
from numbers import Real
from portfolio_app.research_charts import PALETTE

FONT = 'system-ui, -apple-system, "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif'
TEXT = '#16233A'
MUTED = '#5B6B80'
SURFACE = '#FFFFFF'
GRID = '#E4EAF2'
ZERO = '#CCD6E4'

PROFILES = {
    'result-primary': {
        'height': 380,
        'margin': {'l': 16, 'r': 60, 't': 44, 'b': 36},
        'legend': {'y': 1.0, 'yanchor': 'bottom', 'font': {'size': 12}},
        'xaxis': {'nticks': 5, 'ticklabelstep': 1, 'tickfont': {'size': 12}},
        'yaxis': {'nticks': 5, 'tickfont': {'size': 12}},
        'yaxis2': {'nticks': 3, 'tickfont': {'size': 12}},
    },
}

PROFILE_TICK_COUNTS = {'yaxis': 5, 'yaxis2': 3}
_NICE_STEPS = (1, 2, 2.5, 5, 10)


def _nice_step(value):
    power = 10.0 ** math.floor(math.log10(value))
    return next(factor * power for factor in _NICE_STEPS
                if factor * power >= value * (1 - 1e-12))


def _nice_ticks(values, count):
    if len(values) < 2:
        return None
    low, high = min(values), max(values)
    if low == high:
        high += max(abs(high) * .02, .01)
    span = high - low
    if not math.isfinite(span):
        return None
    step = _nice_step(max(span / (count - 1), 1e-10))
    first_possible = math.ceil(high / step - (count - 1) - 1e-9)
    last_possible = math.floor(low / step + 1e-9)
    if first_possible > last_possible:
        # Reserve one interval for alignment when neither endpoint is on the grid.
        step = _nice_step(span / (count - 2))
        first_possible = math.ceil(high / step - (count - 1) - 1e-9)
        last_possible = math.floor(low / step + 1e-9)
    centered = round(low / step + span / (2 * step)) - count // 2
    first = min(max(centered, first_possible), last_possible)
    ticks = [(first + index) * step for index in range(count)]
    pad = step * .02
    return {'tickmode': 'array', 'tickvals': [round(value, 10) for value in ticks],
            'range': [round(ticks[0] - pad, 10), round(ticks[-1] + pad, 10)]}


def _profile_tick_layout(fig, existing):
    layout = {}
    for axis, count in PROFILE_TICK_COUNTS.items():
        if axis not in existing:
            continue
        axis_ref = axis.replace('axis', '')
        values = []
        for trace in fig.data:
            if (getattr(trace, 'yaxis', None) or 'y') != axis_ref or getattr(trace, 'y', None) is None:
                continue
            values.extend(float(value) for value in trace.y
                          if isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value))
        if ticks := _nice_ticks(values, count):
            layout[axis] = ticks
    return layout


def apply_profile(fig, name):
    """Merge profile overrides into the figure without creating new axes."""
    try:
        spec = PROFILES[name]
    except KeyError as error:
        raise ValueError(f'unknown chart profile: {name}') from error

    existing = fig.layout.to_plotly_json()
    overrides = {key: value for key, value in spec.items()
                 if key not in ('xaxis', 'yaxis', 'yaxis2') or key in existing}
    fig.update_layout(**overrides)
    if name == 'result-primary':
        fig.update_layout(**_profile_tick_layout(fig, existing))
    return fig


def layout_theme():
    """Return fresh layout defaults for an analytical figure."""
    return {
        'font': {'family': FONT, 'size': 13, 'color': TEXT},
        'paper_bgcolor': SURFACE,
        'plot_bgcolor': SURFACE,
        'colorway': list(PALETTE),
        'margin': {'l': 18, 'r': 56, 't': 56, 'b': 44},
        'legend': {'orientation': 'h', 'x': 0, 'y': 1.04, 'yanchor': 'bottom',
                   'font': {'size': 13, 'color': TEXT}},
        'hovermode': 'x unified',
        'hoverlabel': {'bgcolor': SURFACE, 'bordercolor': ZERO,
                       'font': {'family': FONT, 'size': 13, 'color': TEXT}},
        'xaxis': {'showgrid': False, 'gridcolor': GRID, 'zerolinecolor': ZERO},
        'yaxis': {'side': 'right', 'showgrid': True, 'gridcolor': GRID,
                  'zeroline': True, 'zerolinecolor': ZERO},
    }


def empty_annotation_style():
    return {'font': {'family': FONT, 'size': 13, 'color': MUTED}}


def apply_theme(fig, *, profile=None):
    """Apply display styles while preserving chart-specific axis and hover settings."""
    theme = layout_theme()
    x_style = theme.pop('xaxis')
    y_style = theme.pop('yaxis')
    # Layout overrides keep room for categorical ticks and multi-panel charts.
    theme['margin'].update(fig.layout.margin.to_plotly_json())
    if fig.layout.hovermode is not None:
        theme['hovermode'] = fig.layout.hovermode
    fig.update_layout(**theme)

    xaxes, yaxes = list(fig.select_xaxes()), list(fig.select_yaxes())
    for axis in xaxes:
        axis.update(x_style)
    for axis in yaxes:
        style = dict(y_style)
        if axis.showgrid is not None:
            style['showgrid'] = axis.showgrid
        if axis.zeroline is not None:
            style['zeroline'] = axis.zeroline
        if axis.side is not None or len(yaxes) > 1:
            style.pop('side')
        axis.update(style)

    if not fig.data:
        fig.update_annotations(**empty_annotation_style())
    if profile is not None:
        apply_profile(fig, profile)
    return fig
