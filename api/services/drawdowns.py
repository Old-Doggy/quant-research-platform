"""Describe observed underwater periods in an archived curve."""
from itertools import groupby
import math


def _value(point):
    value = point.get('drawdown')
    return value if type(value) in (int, float) and math.isfinite(value) else None


def _underwater_spans(values):
    offset = 0
    for underwater, group in groupby(values, key=lambda value: value is not None and value < 0):
        end = offset + sum(1 for _ in group)
        if underwater:
            yield offset, end
        offset = end


def longest_underwater(curve):
    values = [_value(point) for point in curve]
    if not values or None in values:
        return None
    return max((end - start for start, end in _underwater_spans(values)), default=0)


def top_drawdowns(curve):
    values = [_value(point) if point.get('date') else None for point in curve]
    periods = []
    for start, end in _underwater_spans(values):
        if start == 0 or values[start - 1] != 0:
            continue
        recovered = end < len(values) and values[end] == 0
        if not recovered and end < len(values):
            continue
        trough = min(range(start, end), key=values.__getitem__)
        last = end if recovered else end - 1
        periods.append({
            'start': curve[start - 1]['date'], 'trough': curve[trough]['date'], 'end': curve[last]['date'],
            'depth': values[trough], 'days': end - start, 'recovered': recovered,
            'recovery': end - trough if recovered else None,
        })
    return sorted(periods, key=lambda item: item['depth'])[:5]
