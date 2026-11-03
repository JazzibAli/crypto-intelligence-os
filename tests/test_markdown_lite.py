"""Tests for the tiny Markdown converter (cio.markdown_lite)."""

from __future__ import annotations

import re
import unittest

from cio.markdown_lite import to_html


class Blocks(unittest.TestCase):
    def test_headings_and_paragraphs(self):
        html = to_html("# Title\n\n## Section\n\nFirst line\nsecond line\n\nNext paragraph")
        self.assertEqual(html, "<h1>Title</h1>\n<h2>Section</h2>\n<p>First line second line</p>\n<p>Next paragraph</p>")

    def test_empty_input(self):
        self.assertEqual(to_html(""), "")

    def test_bullets_can_be_nested(self):
        html = to_html("- one\n- two\n  - inner a\n  - inner b\n- three")
        self.assertEqual(html, "<ul><li>one</li><li>two<ul><li>inner a</li><li>inner b</li></ul></li><li>three</li></ul>")

    def test_a_table_with_a_header(self):
        html = to_html("| A | B |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |")
        self.assertIn("<thead><tr><th>A</th><th>B</th></tr></thead>", html)
        self.assertEqual(html.count("<tr>"), 3)
        self.assertIn("<td>3</td><td>4</td>", html)

    def test_a_table_without_a_separator_has_no_header(self):
        html = to_html("| 1 | 2 |\n| 3 | 4 |")
        self.assertNotIn("<thead>", html)
        self.assertEqual(html.count("<tr>"), 2)

    def test_blocks_can_follow_each_other_without_blank_lines(self):
        html = to_html("## Head\n- item\n| a |\n|---|\n| b |\ntext")
        for fragment in ("<h2>Head</h2>", "<ul><li>item</li></ul>", "<table>", "<p>text</p>"):
            self.assertIn(fragment, html)


class Inline(unittest.TestCase):
    def test_bold_code_and_whole_line_italics(self):
        self.assertIn("<strong>bold</strong>", to_html("a **bold** word"))
        self.assertIn("<code>x_y</code>", to_html("see `x_y` now"))
        self.assertEqual(to_html("_all italic here_"), "<p><em>all italic here</em></p>")

    def test_markers_inside_code_are_left_alone(self):
        self.assertIn("<code>**not bold**</code>", to_html("`**not bold**`"))

    def test_underscores_inside_words_are_not_italics(self):
        self.assertEqual(to_html("snake_case_name here"), "<p>snake_case_name here</p>")

    def test_everything_is_escaped_so_provider_text_cannot_become_html(self):
        hostile = "<script>alert('x')</script> & <img src=x onerror=alert(1)>"
        for markdown in (hostile, f"## {hostile}", f"- {hostile}", f"| {hostile} |\n|---|\n| {hostile} |", f"`{hostile}`",
                         f"**{hostile}**", f"_{hostile}_"):
            with self.subTest(markdown=markdown[:12]):
                html = to_html(markdown)
                self.assertNotIn("<script", html)
                self.assertNotIn("<img", html)
                self.assertIn("&lt;", html)


class RealReports(unittest.TestCase):
    def test_every_section_heading_of_a_report_becomes_an_h2(self):
        from datetime import datetime, timezone
        from cio.pipeline import run_ingest
        from cio.report import build_asset_report
        from cio.screener import ScreenConfig
        from cio.storage import Database
        import tempfile
        from pathlib import Path
        from test_pipeline import Clock, RecordingProvider

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "mock"
            clock = Clock()
            run_ingest(RecordingProvider(clock), root, top=3, days=200, clock=clock)
            text = build_asset_report(Database(root / "cio.sqlite3"), "mock-coin-001", ScreenConfig(), "mock",
                                      datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc))
        html = to_html(text)
        self.assertEqual(html.count("<h2>"), 20)
        self.assertNotIn("**", html)
        self.assertIsNone(re.search(r"(?m)^- ", html))
        self.assertIn("<table>", html)


if __name__ == "__main__":
    unittest.main()
