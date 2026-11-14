"""Money and time as a person reads them: the CLI table and the panel."""

from __future__ import annotations

from hrono.server.i18n import gettext


def duration(seconds: float) -> str:
    """Model time in the unit a person reads it in."""
    if seconds < 60:
        return gettext("{value}s", value=f"{seconds:.1f}")
    if seconds < 3600:
        return gettext("{value}m", value=f"{seconds / 60:.1f}")
    return gettext("{value}h", value=f"{seconds / 3600:.2f}")


def usd(amount: object, billed: bool) -> str:
    """A money figure, "unknown" when unpriced, "-" when not billed so."""
    if not billed or not isinstance(amount, dict):
        return "-"
    known = amount.get("usd")
    if known is None:
        return "unknown"
    return dollars(float(known))


def dollars(amount: float) -> str:
    """Money in cents; a fraction of a cent reads "<$0.01", never $0.0000.

    The one rule for every figure the dashboard and the CLI show.
    """
    return "<$0.01" if 0 < amount < 0.005 else f"${amount:,.2f}"
