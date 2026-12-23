"""Human-readable terminal, JSON, and Markdown reporting for Zipf analysis."""

from __future__ import annotations

import json
from typing import Any

from .parser import FilingData
from .zipf import AlertLevel, ZipfReport


def format_terminal_report(report: ZipfReport, filing: FilingData | None = None) -> str:
    """Format a clean ASCII report with distribution table, bars, and alert status."""
    lines: list[str] = []
    bar_width = 30

    lines.append("=" * 78)
    if filing:
        title = f"{filing.entity_name}"
        if filing.ticker:
            title += f" ({filing.ticker})"
        lines.append(f"  SEC ZIPF'S LAW FORENSIC REPORT: {title}")
        meta = []
        if filing.form_type:
            meta.append(f"Form: {filing.form_type}")
        if filing.period_end_date:
            meta.append(f"Period End: {filing.period_end_date}")
        if filing.cik:
            meta.append(f"CIK: {filing.cik}")
        if meta:
            lines.append("  " + " | ".join(meta))
        if filing.source:
            lines.append(f"  Source: {filing.source}")
    else:
        lines.append("  SEC ZIPF'S LAW FORENSIC REPORT")
    lines.append("=" * 78)

    banner = {
        AlertLevel.NORMAL: "[NORMAL]  Distribution conforms to Zipf's Law within expected bounds.",
        AlertLevel.WARNING: "[WARNING] Elevated deviation from Zipf's Law — manual review advised.",
        AlertLevel.ALERT: "[ALERT]   ANOMALOUS DEVIATION FROM ZIPF'S LAW — POTENTIAL IRREGULARITY!",
    }[report.alert_level]
    lines.append(f"  Status:        {banner}")
    lines.append(f"  Anomaly Score: {report.anomaly_score:.2f} / 100.00")
    lines.append("")

    # Summary metrics
    lines.append("  Key Zipf's Law Metrics (Leading Digits 1-9 vs Ideal Zipf s=1.000):")
    lines.append(f"    Sample Size (non-zero facts):  {report.sample_size:,}")
    if filing:
        lines.append(
            f"    Excluded (zeros / duplicates): {filing.zero_values_excluded:,} / {filing.duplicates_excluded:,}"
        )
    lines.append(f"    Zipf Exponent (s):             {report.zipf_exponent:.4f}   (ideal = 1.0000)")
    lines.append(f"    Log-Log R²:                    {report.r_squared:.4f}   (ideal = 1.0000)")
    lines.append(f"    Mean Absolute Deviation (MAD): {report.mad:.5f}  (warn ≥ 0.030, alert ≥ 0.045)")
    lines.append(f"    Kolmogorov-Smirnov (KS):       {report.ks_statistic:.5f}  (warn ≥ 0.120, alert ≥ 0.180)")
    lines.append(f"    Total Variation Distance:      {report.total_variation_distance:.5f}")
    lines.append(f"    Jensen-Shannon Divergence:     {report.jensen_shannon_divergence:.5f} bits")
    lines.append(f"    Chi-Squared (df=8):            {report.chi_squared:.3f} (p = {report.chi_squared_p_value:.4g})")
    lines.append(f"    Spearman Rank Correlation (ρ): {report.spearman_rho:.4f}   (ideal = 1.0000)")
    lines.append("")

    # Digit distribution table
    lines.append("  Leading-Digit Distribution (Observed vs Zipf s=1):")
    lines.append("  Digit |  Count | Obs %  | Zipf % |  Diff  |  z-score | Distribution (#=obs, |=Zipf)")
    lines.append("  ------+--------+--------+--------+--------+----------+-------------------------------")
    max_scale = max(40.0, max(d.observed_pct for d in report.digit_stats) + 2.0)

    for ds in report.digit_stats:
        obs_len = int(round((ds.observed_pct / max_scale) * bar_width))
        exp_pos = min(bar_width - 1, int(round((ds.expected_zipf_pct / max_scale) * bar_width)))
        bar_chars = [" "] * bar_width
        for i in range(min(obs_len, bar_width)):
            bar_chars[i] = "#"
        bar_chars[exp_pos] = "|" if bar_chars[exp_pos] == " " else "+"
        flag_str = " !" if ds.flagged else "  "
        lines.append(
            f"    {ds.digit}   | {ds.count:6d} | {ds.observed_pct:5.2f}% | {ds.expected_zipf_pct:5.2f}% | "
            f"{ds.deviation_pct:+5.2f}% | {ds.z_score:+7.2f}{flag_str}| {''.join(bar_chars)}"
        )

    if report.two_digit_summary:
        td = report.two_digit_summary
        top_str = ", ".join(f"{tok}({cnt})" for tok, cnt in td.top_tokens[:6])
        lines.append("")
        lines.append("  Secondary Check — 2-Significant-Digit Mantissa Rank-Frequency (10-99):")
        lines.append(
            f"    Unique tokens: {td.unique_tokens}/90 | Exponent s={td.zipf_exponent:.3f} | "
            f"R²={td.r_squared:.3f} | KS={td.ks_statistic:.3f}"
        )
        lines.append(f"    Most frequent mantissas: {top_str}")

    if report.alert_reasons:
        lines.append("")
        lines.append("  Triggered Thresholds:")
        for reason in report.alert_reasons:
            lines.append(f"    - {reason}")

    if report.warnings:
        lines.append("")
        lines.append("  Diagnostic Notes:")
        for w in report.warnings:
            lines.append(f"    * {w}")

    lines.append("=" * 78)
    return "\n".join(lines)


def build_json_payload(report: ZipfReport, filing: FilingData | None = None) -> dict[str, Any]:
    """Build a structured JSON-serializable dictionary for programmatic pipelines."""
    payload: dict[str, Any] = {
        "filing": {
            "source": filing.source,
            "entity_name": filing.entity_name,
            "ticker": filing.ticker,
            "cik": filing.cik,
            "form_type": filing.form_type,
            "period_end_date": filing.period_end_date,
            "fiscal_year": filing.fiscal_year,
            "fiscal_period": filing.fiscal_period,
            "total_raw_numeric_elements": filing.total_raw_numeric_elements,
            "zero_values_excluded": filing.zero_values_excluded,
            "duplicates_excluded": filing.duplicates_excluded,
            "unit_counts": filing.unit_counts,
        }
        if filing
        else None,
        "zipf_analysis": report.to_dict(),
    }
    return payload


def format_json_report(report: ZipfReport, filing: FilingData | None = None) -> str:
    return json.dumps(build_json_payload(report, filing), indent=2)
