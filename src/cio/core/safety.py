"""Hard safety rules.

These are constants, not settings, on purpose: nothing in ``.env`` or on the
command line can change them. Editing this file is the only way, and that
should happen only after the separate approval, security review and validation
steps described in docs/ROADMAP.md (live trading is NOT planned).
"""

from typing import Final

from cio.core.exceptions import SafetyError

LIVE_TRADING_ENABLED: Final[bool] = False
ZERO_INVESTMENT_MODE: Final[bool] = True


def assert_paper_only(action: str) -> None:
    """Block ``action`` unless live trading is enabled (it never is here).

    Call this first in any future function that could touch real money.
    """
    if not LIVE_TRADING_ENABLED:
        raise SafetyError(
            f"Blocked: '{action}' could involve real money, but live trading is "
            "disabled in this project. Use paper trading instead."
        )
