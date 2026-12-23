#!/usr/bin/env python3
"""Benchmark sec-zipf-analyzer across 6 public company SEC 10-K XML filings
plus 2 synthetic anomalous filings to verify alert sensitivity.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sec_zipf.charts import save_zipf_svg
from sec_zipf.fetcher import fetch_sec_xml
from sec_zipf.parser import FilingData, parse_xbrl_xml
from sec_zipf.report import build_json_payload, format_terminal_report
from sec_zipf.zipf import analyze_zipf

REAL_10K_FILINGS = [
    (
        "AAPL",
        "Apple Inc.",
        "https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926_htm.xml",
    ),
    (
        "MSFT",
        "Microsoft Corp.",
        "https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630_htm.xml",
    ),
    (
        "WMT",
        "Walmart Inc.",
        "https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/wmt-20260131_htm.xml",
    ),
    (
        "JPM",
        "JPMorgan Chase & Co.",
        "https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231_htm.xml",
    ),
    (
        "XOM",
        "Exxon Mobil Corp.",
        "https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/xom-20251231_htm.xml",
    ),
    (
        "JNJ",
        "Johnson & Johnson",
        "https://www.sec.gov/Archives/edgar/data/200406/000020040626000016/jnj-20251228_htm.xml",
    ),
]


def main() -> None:
    out_dir = ROOT / "examples"
    charts_dir = out_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    json_results = []

    for ticker, label, url in REAL_10K_FILINGS:
        print(f"Fetching & analyzing {ticker} ({label})...")
        doc = fetch_sec_xml(url)
        filing = parse_xbrl_xml(doc.content, source=doc.resolved_url)
        if not filing.ticker:
            filing.ticker = ticker
        report = analyze_zipf(filing.magnitudes)
        print(format_terminal_report(report, filing))

        chart_path = charts_dir / f"{ticker.lower()}_10k_zipf.svg"
        save_zipf_svg(report, chart_path, filing=filing)
        json_results.append(build_json_payload(report, filing))

        rows.append(
            (
                ticker,
                filing.entity_name,
                filing.period_end_date or "N/A",
                report.sample_size,
                report.zipf_exponent,
                report.r_squared,
                report.mad,
                report.ks_statistic,
                report.spearman_rho,
                report.anomaly_score,
                report.alert_level.value,
                f"charts/{chart_path.name}",
            )
        )

    # Synthetic control tests (fabricated/manipulated data) to prove alerts trigger
    rng = random.Random(2026)
    synth_cases = [
        (
            "SYNTH-UNIF",
            "Synthetic Uniform Random (Fraud Control)",
            [rng.uniform(1_000, 1_000_000) for _ in range(1_200)],
        ),
        (
            "SYNTH-PAD",
            "Synthetic Threshold-Padded ($450k-$550k Control)",
            [abs(rng.gauss(500_000, 45_000)) for _ in range(1_200)],
        ),
    ]
    for code, name, nums in synth_cases:
        filing = FilingData(
            source="synthetic",
            entity_name=name,
            ticker=code,
            form_type="SYNTHETIC",
            period_end_date="N/A",
        )
        report = analyze_zipf(nums)
        print(format_terminal_report(report, filing))
        chart_path = charts_dir / f"{code.lower()}_zipf.svg"
        save_zipf_svg(report, chart_path, filing=filing)
        json_results.append(build_json_payload(report, filing))
        rows.append(
            (
                code,
                name,
                "N/A",
                report.sample_size,
                report.zipf_exponent,
                report.r_squared,
                report.mad,
                report.ks_statistic,
                report.spearman_rho,
                report.anomaly_score,
                report.alert_level.value,
                f"charts/{chart_path.name}",
            )
        )

    # Write Markdown summary
    md_lines = [
        "# SEC 10-K Zipf's Law Benchmark Results",
        "",
        "Generated deterministically by `examples/run_benchmark.py` (zero AI).",
        "",
        "## Summary Table",
        "",
        "| Ticker | Entity | Period End | Facts (N) | Zipf `s` | Log-Log `R²` | MAD | KS | Spearman `ρ` | Score | Status | Chart |",
        "|--------|--------|------------|----------:|---------:|-------------:|------:|-----:|-------------:|------:|--------|-------|",
    ]
    for (
        ticker,
        entity,
        period,
        n,
        s_val,
        r2,
        mad,
        ks,
        rho,
        score,
        status,
        chart_rel,
    ) in rows:
        md_lines.append(
            f"| **{ticker}** | {entity} | {period} | {n:,} | {s_val:.3f} | {r2:.3f} | "
            f"{mad:.4f} | {ks:.4f} | {rho:.3f} | {score:.1f} | **{status}** | [SVG]({chart_rel}) |"
        )

    md_lines.extend(
        [
            "",
            "## SEC Filing URLs Tested",
            "",
        ]
    )
    for ticker, label, url in REAL_10K_FILINGS:
        md_lines.append(f"- **{ticker}** ({label}): `{url}`")

    (out_dir / "benchmark_results.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    (out_dir / "benchmark_results.json").write_text(json.dumps(json_results, indent=2), encoding="utf-8")
    print(f"\nSaved benchmark summary to {out_dir / 'benchmark_results.md'}")


if __name__ == "__main__":
    main()
