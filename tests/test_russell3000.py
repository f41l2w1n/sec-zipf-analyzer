"""Unit tests for Russell 3000 constituent parsing and output generation."""

import tempfile
import unittest
from pathlib import Path

from sec_zipf.russell3000 import _core_name, _norm_name, _parse_russell3000_csv, _write_r3000_outputs


class TestRussell3000(unittest.TestCase):
    def test_name_normalization(self):
        self.assertEqual(_norm_name("AES Corp/The"), "aes corp")
        self.assertEqual(_core_name("Papa John's International Inc"), _core_name("PAPA JOHNS INTERNATIONAL INC"))
        self.assertEqual(_core_name("Albertsons Cos Inc"), _core_name("ALBERTSONS COMPANIES, INC."))

    def test_parse_russell3000_csv(self):
        sample = (
            "Symbol,Name,CIK,CUSIP,ValUSD\n"
            "CROX,Crocs Inc,0001352952,227046109,123456.78\n"
            "DUOL,Duolingo Inc,1562088,26603R106,98765.00\n"
        )
        rows = _parse_russell3000_csv(sample)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].symbol, "CROX")
        self.assertEqual(rows[1].cik, "0001562088")

    def test_write_r3000_outputs_10k_and_10q(self):
        records = [
            {
                "symbol": "CROX",
                "name": "Crocs Inc",
                "cik": "0001352952",
                "form": "10-K",
                "filing_date": "2026-02-20",
                "report_date": "2025-12-31",
                "xml_url": "https://www.sec.gov/example/crox_htm.xml",
                "sample_size": 900,
                "zipf_exponent": 0.92,
                "r_squared": 0.98,
                "mad": 0.012,
                "ks_statistic": 0.04,
                "spearman_rho": 0.98,
                "anomaly_score": 18.0,
                "status": "NORMAL",
                "alert_reasons": [],
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            _write_r3000_outputs(out, records, urls_only=False, form="10-K")
            self.assertTrue((out / "russell3000_10k_urls.csv").is_file())
            self.assertTrue((out / "russell3000_10k_urls.txt").is_file())
            self.assertTrue((out / "russell3000_summary.md").is_file())

            _write_r3000_outputs(out, records, urls_only=True, form="10-Q")
            self.assertTrue((out / "russell3000_10q_urls.csv").is_file())
            self.assertTrue((out / "russell3000_10q_urls.txt").is_file())


if __name__ == "__main__":
    unittest.main()
