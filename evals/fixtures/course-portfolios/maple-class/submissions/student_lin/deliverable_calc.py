"""Dechow & Dichev (2002) Accruals Quality estimator.

Author note (Student Lin):
Added cross-sectional 1%/99% winsorization helper and explicit consecutive-year
checks after reviewing the assistant's draft implementation.
"""

from __future__ import annotations

import math
from typing import Iterable, List, Optional


def winsorize_series(values: Iterable[float], lower_q: float = 0.01, upper_q: float = 0.99) -> List[float]:
    """Student-authored winsorization guard to limit micro-firm ratio outliers."""
    xs = list(values)
    if not xs:
        return []
    ordered = sorted(xs)
    n = len(ordered)
    lo = ordered[max(0, min(n - 1, int(math.floor(lower_q * (n - 1)))))]
    hi = ordered[max(0, min(n - 1, int(math.ceil(upper_q * (n - 1)))))]
    return [min(max(v, lo), hi) for v in xs]


def compute_avg_assets(assets_lag: float, assets_curr: float) -> Optional[float]:
    """Scale flow variables by average total assets to avoid growth-rate denominator bias."""
    avg = 0.5 * (assets_lag + assets_curr)
    return avg if avg > 0 else None


def rolling_five_year_std(years: List[int], residuals: List[float]) -> List[Optional[float]]:
    """Compute 5-year rolling std dev only when 5 consecutive years exist."""
    out: List[Optional[float]] = []
    for idx in range(len(years)):
        if idx < 4 or (years[idx] - years[idx - 4]) != 4:
            out.append(None)
            continue
        window = residuals[idx - 4 : idx + 1]
        mean = sum(window) / 5.0
        var = sum((r - mean) ** 2 for r in window) / 4.0
        out.append(math.sqrt(var))
    return out
