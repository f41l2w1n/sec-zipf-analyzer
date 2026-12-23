#!/usr/bin/env python3
"""Convenience script to resolve latest 10-K XMLs and run Zipf analysis across the Russell 3000.

Examples:
    # Resolve & analyze latest 10-K filings for the Russell 3000 (resumable):
    python3 scripts/scan_russell3000_10k.py --resume

    # Only build the manifest of latest 10-K XML URLs for the Russell 3000:
    python3 scripts/scan_russell3000_10k.py --urls-only

    # Quick test on the top 20 Russell 3000 companies or specific tickers:
    python3 scripts/scan_russell3000_10k.py --limit 20
    python3 scripts/scan_russell3000_10k.py --tickers CROX,DUOL,RKLB,SOFI,ELF
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sec_zipf.cli import main

if __name__ == "__main__":
    extra_args = list(sys.argv[1:])
    defaults = ["--form", "10-K"]
    if "--output-dir" not in extra_args:
        defaults.extend(["--output-dir", "russell3000_10k_output"])
    raise SystemExit(main(["russell3000", *defaults, *extra_args]))
