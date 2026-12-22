"""How numbers and dates are written in the app."""

from __future__ import annotations


def fmt_k(value) -> str:
    """1,129,370 -> 1.129M; 86,501 -> 86.5k."""
    if value is None:
        return "—"
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:.3f}M"
    if abs(value) >= 1_000:
        return f"{value / 1_000:.1f}k"
    return f"{value:.0f}"


def fmt_int(value) -> str:
    return "—" if value is None else f"{value:,.0f}"


# The app's font has no "−", and a borrowed one would sit off the line
MINUS = "–"


def signed(value) -> str:
    return f"{'+' if value >= 0 else MINUS}{abs(value):,.0f}"


def pct(value, digits=1) -> str:
    return "—" if value is None else f"{value * 100:.{digits}f}%"


def signed_pct(value) -> str:
    return f"{'+' if value >= 0 else MINUS}{abs(value) * 100:.1f}%"


def when(dt) -> str:
    return f"{dt:%a %b %d, %H:%M}"
