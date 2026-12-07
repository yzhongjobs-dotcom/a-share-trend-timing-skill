"""Frozen Iteration 06 no-meaningful-pullback arm; pure causal feature evaluator."""
from math import isfinite
from typing import NamedTuple


class Features(NamedTuple):
    prior_trend: bool
    prior_drawdown_atr: float
    prior_impulse: float
    impulse: float
    positive_decision_close: bool
    eligible: bool


def max_ordered_drawdown(closes):
    """Peak precedes trough; a monotonically rising sequence has zero drawdown."""
    peak = max_drop = None
    for close in closes:
        peak = close if peak is None else max(peak, close)
        max_drop = peak - close if max_drop is None else max(max_drop, peak - close)
    return 0. if max_drop is None else max_drop


def impulse(x, t):
    scale = x.atr(t - 1)
    if not isfinite(scale) or scale <= 0:
        return float("nan")
    return ((x.c[t] - x.c[t - 5]) - (x.c[t] - x.c[t - 20]) / 4) / scale


def acceleration(x, t, threshold=1.):
    """T-close signal, x supplies c, ma(window,t), atr(t). Earliest t=65."""
    if not 65 <= t < len(x.c):
        return None
    prior_60 = x.ma(60, t - 1)
    prior_trend = x.c[t - 1] > x.ma(20, t - 1) > prior_60 > x.ma(60, t - 6)
    scale = x.atr(t - 1)
    drawdown = (max_ordered_drawdown(x.c[t - 10:t]) / scale
                if isfinite(scale) and scale > 0 else float("nan"))
    prev, curr = impulse(x, t - 1), impulse(x, t)
    positive = x.c[t] > x.c[t - 1]
    return Features(prior_trend, drawdown, prev, curr, positive,
                    prior_trend and drawdown <= 1.5 and prev < threshold <= curr and positive)
