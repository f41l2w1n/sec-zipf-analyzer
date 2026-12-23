"""Unit tests for SVG chart rendering and terminal/JSON report formatting."""

import json
import random
import tempfile
import unittest
from pathlib import Path

from sec_zipf.charts import render_zipf_svg, save_zipf_svg
from sec_zipf.parser import FilingData
from sec_zipf.report import format_json_report, format_terminal_report
from sec_zipf.zipf import analyze_zipf


class TestChartsAndReport(unittest.TestCase):
    def setUp(self):
        rng = random.Random(42)
        self.report = analyze_zipf([10 ** rng.uniform(2, 7) for _ in range(800)])
        self.filing = FilingData(
            source="https://www.sec.gov/example.xml",
            entity_name="Test Corp",
            ticker="TEST",
            cik="0000000001",
            form_type="10-K",
            period_end_date="2025-12-31",
        )

    def test_svg_render_and_save(self):
        svg = render_zipf_svg(self.report, self.filing)
        self.assertTrue(svg.startswith("<svg "))
        self.assertTrue(svg.endswith("</svg>"))
        self.assertIn("Test Corp", svg)
        with tempfile.TemporaryDirectory() as tmp:
            out = save_zipf_svg(self.report, Path(tmp) / "chart.svg", self.filing)
            self.assertTrue(out.is_file())
            self.assertGreater(out.stat().st_size, 1000)

    def test_terminal_and_json_reports(self):
        txt = format_terminal_report(self.report, self.filing)
        self.assertIn("Test Corp (TEST)", txt)
        self.assertIn("Zipf Exponent (s):", txt)

        js = format_json_report(self.report, self.filing)
        parsed = json.loads(js)
        self.assertEqual(parsed["filing"]["ticker"], "TEST")
        self.assertEqual(parsed["zipf_analysis"]["alert_level"], "NORMAL")
        self.assertEqual(len(parsed["zipf_analysis"]["digit_stats"]), 9)


if __name__ == "__main__":
    unittest.main()
