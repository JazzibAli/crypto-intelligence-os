"""Guards the project files that protect you (template and Git ignore rules)."""

from __future__ import annotations

from pathlib import Path

from dotenv import dotenv_values

from cio.core.config import load_settings
from helpers import IsolatedTestCase

ROOT = Path(__file__).resolve().parent.parent


class ProjectFiles(IsolatedTestCase):
    def test_env_example_is_a_valid_configuration(self):
        values = {k: v for k, v in dotenv_values(ROOT / ".env.example").items() if v is not None}
        settings = load_settings(env=values)
        self.assertEqual(settings.data_mode, "mock")
        self.assertIsNone(settings.coingecko_api_key)  # the template must hold no key

    def test_env_file_is_ignored_by_git(self):
        lines = [line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()]
        self.assertIn(".env", lines)
