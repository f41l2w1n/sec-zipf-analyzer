"""Unit tests for SEC EDGAR XML resolver and S&P 500 constituent parsing."""

import tempfile
import unittest
from pathlib import Path

from sec_zipf.edgar import EdgarResolveError, normalize_cik, select_instance_xml
from sec_zipf.sp500 import _parse_constituents_csv, _write_outputs


class TestEdgarAndSp500(unittest.TestCase):
    def test_normalize_cik(self):
        self.assertEqual(normalize_cik(320193), "0000320193")
        self.assertEqual(normalize_cik("0000789019"), "0000789019")
        with self.assertRaises(EdgarResolveError):
            normalize_cik("not-a-cik")

    def test_select_instance_xml_prefers_htm_xml(self):
        items = [
            {"name": "FilingSummary.xml", "size": 50000},
            {"name": "aapl-20260926_cal.xml", "size": 90000},
            {"name": "aapl-20260926_pre.xml", "size": 200000},
            {"name": "aapl-20260926_htm.xml", "size": 1500000},
            {"name": "R1.xml", "size": 12000},
        ]
        self.assertEqual(select_instance_xml(items), "aapl-20260926_htm.xml")

    def test_select_instance_xml_fallback_classic_xbrl(self):
        items = [
            {"name": "FilingSummary.xml", "size": 50000},
            {"name": "corp-20191231_lab.xml", "size": 400000},
            {"name": "corp-20191231_def.xml", "size": 100000},
            {"name": "corp-20191231.xml", "size": 950000},
        ]
        self.assertEqual(select_instance_xml(items), "corp-20191231.xml")

    def test_select_instance_xml_none_when_only_linkbases(self):
        items = [
            {"name": "FilingSummary.xml", "size": 50000},
            {"name": "x_cal.xml", "size": 10000},
            {"name": "R12.xml", "size": 8000},
        ]
        self.assertIsNone(select_instance_xml(items))

    def test_parse_constituents_csv(self):
        sample = (
            "Symbol,Security,GICS Sector,GICS Sub-Industry,CIK\n"
            "AAPL,Apple Inc.,Information Technology,Tech Hardware,0000320193\n"
            "BRK.B,Berkshire Hathaway,Financials,Multi-Sector Holdings,1067983\n"
        )
        rows = _parse_constituents_csv(sample)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].symbol, "AAPL")
        self.assertEqual(rows[0].cik, "0000320193")
        self.assertEqual(rows[1].symbol, "BRK.B")
        self.assertEqual(rows[1].cik, "0001067983")

    def test_write_outputs_generates_manifests_and_summary(self):
        records = [
            {
                "symbol": "AAPL",
                "name": "Apple Inc.",
                "sector": "Information Technology",
                "cik": "0000320193",
                "form": "10-K",
                "filing_date": "2026-11-03",
                "report_date": "2026-09-26",
                "xml_url": "https://www.sec.gov/example/aapl_htm.xml",
                "sample_size": 885,
                "zipf_exponent": 0.947,
                "r_squared": 0.983,
                "mad": 0.0141,
                "ks_statistic": 0.0336,
                "spearman_rho": 0.920,
                "anomaly_score": 19.2,
                "status": "NORMAL",
                "alert_reasons": [],
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            _write_outputs(out, records, urls_only=False)
            self.assertTrue((out / "sp500_results.json").is_file())
            self.assertTrue((out / "sp500_10k_urls.csv").is_file())
            self.assertTrue((out / "sp500_10k_urls.txt").is_file())
            self.assertTrue((out / "sp500_summary.csv").is_file())
            self.assertTrue((out / "sp500_summary.md").is_file())
            self.assertIn("aapl_htm.xml", (out / "sp500_10k_urls.txt").read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as tmp10q:
            out10q = Path(tmp10q)
            _write_outputs(out10q, records, urls_only=True, form="10-Q")
            self.assertTrue((out10q / "sp500_10q_urls.csv").is_file())
            self.assertTrue((out10q / "sp500_10q_urls.txt").is_file())


if __name__ == "__main__":
    unittest.main()
