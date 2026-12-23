#!/usr/bin/env python3
"""Convenience script to resolve latest 10-K XMLs and run Zipf analysis across the S&P 500.

Examples:
    # Resolve & analyze all ~500 S&P 500 companies (resumable):
    python3 scripts/scan_sp500.py --output-dir sp500_output --resume

    # Only build the list of latest 10-K XML URLs for the S&P 500:
    python3 scripts/scan_sp500.py --urls-only --output-dir sp500_output

    # Quick smoke test on 10 companies:
    python3 scripts/scan_sp500.py --limit 10 --output-dir sp500_sample
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sec_zipf.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["sp500", *sys.argv[1:]]))
