"""Tests for the hard safety rules (cio.core.safety)."""

from __future__ import annotations

from cio.core import safety
from cio.core.config import load_settings
from cio.core.exceptions import ConfigError, SafetyError
from helpers import IsolatedTestCase


class SafetyRules(IsolatedTestCase):
    def test_live_trading_is_disabled(self):
        self.assertIs(safety.LIVE_TRADING_ENABLED, False)

    def test_zero_investment_mode_is_on(self):
        self.assertIs(safety.ZERO_INVESTMENT_MODE, True)

    def test_real_money_actions_are_blocked(self):
        with self.assertRaisesRegex(SafetyError, "place_order"):
            safety.assert_paper_only("place_order")

    def test_no_setting_can_enable_live_trading(self):
        for name in ("CIO_LIVE_TRADING", "CIO_ENABLE_LIVE_TRADING", "CIO_TRADING_ENABLED"):
            with self.subTest(name=name):
                with self.assertRaises(ConfigError):
                    load_settings(env={name: "true"})
