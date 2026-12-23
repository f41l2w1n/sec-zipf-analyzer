"""Unit tests for XBRL XML and Inline XBRL parsing."""

import unittest

from sec_zipf.parser import XbrlParseError, parse_xbrl_xml

SAMPLE_XBRL = b"""<?xml version="1.0" encoding="UTF-8"?>
<xbrli:xbrl
    xmlns:xbrli="http://www.xbrl.org/2003/instance"
    xmlns:dei="http://xbrl.sec.gov/dei/2024"
    xmlns:us-gaap="http://fasb.org/us-gaap/2024"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dei:EntityRegistrantName contextRef="c1">Acme Corp</dei:EntityRegistrantName>
  <dei:EntityCentralIndexKey contextRef="c1">0001234567</dei:EntityCentralIndexKey>
  <dei:DocumentType contextRef="c1">10-K</dei:DocumentType>
  <dei:DocumentPeriodEndDate contextRef="c1">2025-12-31</dei:DocumentPeriodEndDate>
  <dei:TradingSymbol contextRef="c1">ACME</dei:TradingSymbol>
  <us-gaap:Revenues contextRef="c1" unitRef="usd" decimals="-6">125000000</us-gaap:Revenues>
  <us-gaap:Revenues contextRef="c1" unitRef="usd" decimals="-6">125000000</us-gaap:Revenues>
  <us-gaap:NetIncomeLoss contextRef="c1" unitRef="usd" decimals="-6">-24500000</us-gaap:NetIncomeLoss>
  <us-gaap:OtherIncome contextRef="c1" unitRef="usd" decimals="-6">0</us-gaap:OtherIncome>
  <us-gaap:NilFact contextRef="c1" unitRef="usd" xsi:nil="true"/>
  <us-gaap:CommonStockSharesOutstanding contextRef="c1" unitRef="shares" decimals="0">5000000</us-gaap:CommonStockSharesOutstanding>
</xbrli:xbrl>
"""

SAMPLE_IXBRL = b"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL">
  <body>
    <ix:nonFraction name="us-gaap:Revenues" contextRef="c1" unitRef="usd" scale="6">1,234</ix:nonFraction>
    <ix:nonFraction name="us-gaap:NetIncomeLoss" contextRef="c1" unitRef="usd" scale="6" sign="-">56.7</ix:nonFraction>
  </body>
</html>
"""


class TestParser(unittest.TestCase):
    def test_parse_standard_xbrl_dedup_and_metadata(self):
        filing = parse_xbrl_xml(SAMPLE_XBRL, source="sample.xml")
        self.assertEqual(filing.entity_name, "Acme Corp")
        self.assertEqual(filing.cik, "0001234567")
        self.assertEqual(filing.form_type, "10-K")
        self.assertEqual(filing.period_end_date, "2025-12-31")
        self.assertEqual(filing.ticker, "ACME")
        # 5 numeric elements total: 1 zero excluded, 1 duplicate excluded -> 3 kept
        self.assertEqual(filing.total_raw_numeric_elements, 5)
        self.assertEqual(filing.zero_values_excluded, 1)
        self.assertEqual(filing.duplicates_excluded, 1)
        self.assertEqual(len(filing.facts), 3)
        self.assertEqual(sorted(filing.magnitudes), [5_000_000.0, 24_500_000.0, 125_000_000.0])

    def test_monetary_only_filter(self):
        filing = parse_xbrl_xml(SAMPLE_XBRL, monetary_only=True)
        self.assertEqual(len(filing.facts), 2)
        self.assertTrue(all(f.unit == "usd" for f in filing.facts))

    def test_parse_inline_xbrl(self):
        filing = parse_xbrl_xml(SAMPLE_IXBRL, source="sample.htm")
        self.assertEqual(len(filing.facts), 2)
        self.assertAlmostEqual(filing.facts[0].value, 1_234_000_000.0)
        self.assertAlmostEqual(filing.facts[1].value, -56_700_000.0)

    def test_malformed_xml_raises(self):
        with self.assertRaises(XbrlParseError):
            parse_xbrl_xml(b"<not-closed>")


if __name__ == "__main__":
    unittest.main()
