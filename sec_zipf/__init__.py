"""SEC EDGAR 10-K / 10-Q Zipf's Law Forensic Analyzer."""

from .fetcher import fetch_sec_xml, SecFetchError
from .parser import parse_xbrl_xml, FilingData, NumericFact
from .zipf import (
    analyze_zipf,
    AlertLevel,
    AlertThresholds,
    DigitStat,
    ZipfReport,
    RankFrequencySummary,
)

__all__ = [
    "fetch_sec_xml",
    "SecFetchError",
    "parse_xbrl_xml",
    "FilingData",
    "NumericFact",
    "analyze_zipf",
    "AlertLevel",
    "AlertThresholds",
    "DigitStat",
    "ZipfReport",
    "RankFrequencySummary",
]
__version__ = "1.0.0"
