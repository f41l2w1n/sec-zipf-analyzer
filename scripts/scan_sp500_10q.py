#!/usr/bin/env python3
"""Convenience script to resolve latest 10-Q XMLs and run Zipf analysis across the S&P 500.

Examples:
    # Resolve & analyze latest 10-Q filings for all ~500 S&P 500 companies (resumable):
    python3 scripts/scan_sp500_10q.py --resume

    # Only build the list of latest 10-Q XML URLs for the S&P 500:
    python3 scripts/scan_sp500_10q.py --urls-only

    # Quick run on specific tickers:
    python3 scripts/scan_sp500_10q.py --tickers AAPL,MSFT,NVDA,AMZN,JPM
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sec_zipf.cli import main

if __name__ == "__main__":
    extra_args = list(sys.argv[1:])
    defaults = ["--form", "10-Q"]
    if "--output-dir" not in extra_args:
        defaults.extend(["--output-dir", "sp500_10q_output"])
    raise SystemExit(main(["sp500", *defaults, *extra_args]))
