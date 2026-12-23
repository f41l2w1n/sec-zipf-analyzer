"""SEC EDGAR 10-K / 10-Q Zipf's Law Forensic Analyzer."""

from .edgar import EdgarResolveError, ResolvedFiling, load_sec_ticker_map, resolve_latest_filing_xml
from .fetcher import fetch_sec_xml, SecFetchError
from .parser import parse_xbrl_xml, FilingData, NumericFact
from .russell3000 import (
    RussellConstituent,
    fetch_russell3000_constituents,
    load_russell3000_constituents,
    run_russell3000_pipeline,
)
from .sp500 import Constituent, fetch_sp500_constituents, load_sp500_constituents, run_sp500_pipeline
from .zipf import (
    analyze_zipf,
    AlertLevel,
    AlertThresholds,
    DigitStat,
    ZipfReport,
    RankFrequencySummary,
)

__all__ = [
    "EdgarResolveError",
    "ResolvedFiling",
    "load_sec_ticker_map",
    "resolve_latest_filing_xml",
    "fetch_sec_xml",
    "SecFetchError",
    "parse_xbrl_xml",
    "FilingData",
    "NumericFact",
    "Constituent",
    "fetch_sp500_constituents",
    "load_sp500_constituents",
    "run_sp500_pipeline",
    "analyze_zipf",
    "AlertLevel",
    "AlertThresholds",
    "DigitStat",
    "ZipfReport",
    "RankFrequencySummary",
]
__version__ = "1.0.0"
