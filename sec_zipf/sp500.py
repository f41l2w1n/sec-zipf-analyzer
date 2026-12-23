"""Automated S&P 500 constituent loader and SEC 10-K Zipf scanner."""

from __future__ import annotations

import csv
import io
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TextIO

from .charts import save_zipf_svg
from .edgar import EdgarResolveError, ResolvedFiling, load_sec_ticker_map, normalize_cik, resolve_latest_filing_xml
from .fetcher import SecFetchError, download_url, fetch_sec_xml
from .parser import XbrlParseError, parse_xbrl_xml
from .zipf import AlertLevel, AlertThresholds, analyze_zipf

SP500_CONSTITUENTS_URL = (
    "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
)
BUNDLED_SP500_CSV = Path(__file__).resolve().parent.parent / "data" / "sp500_constituents.csv"


@dataclass(frozen=True)
class Constituent:
    """An S&P 500 index constituent."""

    symbol: str
    name: str
    sector: str
    sub_industry: str
    cik: str


def _parse_constituents_csv(text: str) -> list[Constituent]:
    reader = csv.DictReader(io.StringIO(text))
    constituents: list[Constituent] = []
    for row in reader:
        symbol = (row.get("Symbol") or row.get("symbol") or "").strip().upper()
        if not symbol:
            continue
        raw_cik = (row.get("CIK") or row.get("cik") or "").strip()
        cik = normalize_cik(raw_cik) if raw_cik.isdigit() else ""
        constituents.append(
            Constituent(
                symbol=symbol,
                name=(row.get("Security") or row.get("Name") or symbol).strip(),
                sector=(row.get("GICS Sector") or row.get("Sector") or "").strip(),
                sub_industry=(row.get("GICS Sub-Industry") or "").strip(),
                cik=cik,
            )
        )
    return constituents


def fetch_sp500_constituents(
    *,
    save_to: Path | None = None,
    user_agent: str | None = None,
    timeout: float = 30.0,
) -> list[Constituent]:
    """Fetch the live S&P 500 constituent list from the public dataset."""
    raw = download_url(SP500_CONSTITUENTS_URL, user_agent=user_agent, timeout=timeout).decode("utf-8")
    if save_to is not None:
        save_to.parent.mkdir(parents=True, exist_ok=True)
        save_to.write_text(raw, encoding="utf-8")
    return _parse_constituents_csv(raw)


def load_sp500_constituents(
    *,
    csv_path: str | Path | None = None,
    refresh: bool = False,
    user_agent: str | None = None,
) -> list[Constituent]:
    """Load S&P 500 constituents from local CSV, fetching live if requested or missing."""
    target = Path(csv_path) if csv_path else BUNDLED_SP500_CSV
    if refresh or not target.is_file():
        return fetch_sp500_constituents(save_to=target if not csv_path else None, user_agent=user_agent)
    return _parse_constituents_csv(target.read_text(encoding="utf-8"))


def _write_outputs(
    output_dir: Path,
    records: list[dict],
    *,
    urls_only: bool,
    form: str = "10-K",
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    form_upper = form.strip().upper()
    form_slug = form_upper.lower().replace("-", "").replace("/", "")

    # 1. Full JSON checkpoint / results
    (output_dir / "sp500_results.json").write_text(json.dumps(records, indent=2), encoding="utf-8")

    # 2. Resolved XML URLs manifest (CSV + plain text for `sec-zipf batch --file`)
    url_fields = ["symbol", "name", "sector", "cik", "form", "filing_date", "report_date", "xml_url", "error"]
    with (output_dir / f"sp500_{form_slug}_urls.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=url_fields)
        writer.writeheader()
        for rec in records:
            writer.writerow({k: rec.get(k, "") for k in url_fields})

    urls_txt = [rec["xml_url"] for rec in records if rec.get("xml_url")]
    (output_dir / f"sp500_{form_slug}_urls.txt").write_text("\n".join(urls_txt) + ("\n" if urls_txt else ""), encoding="utf-8")

    if urls_only:
        return

    # 3. Ranked CSV & Markdown summary (sorted by anomaly_score descending)
    analyzed = [r for r in records if r.get("status") in ("NORMAL", "WARNING", "ALERT")]
    errors = [r for r in records if r.get("error")]
    analyzed.sort(key=lambda r: float(r.get("anomaly_score", -1.0)), reverse=True)

    summary_fields = [
        "symbol",
        "name",
        "sector",
        "cik",
        "form",
        "filing_date",
        "report_date",
        "sample_size",
        "zipf_exponent",
        "r_squared",
        "mad",
        "ks_statistic",
        "spearman_rho",
        "anomaly_score",
        "status",
        "alert_reasons",
        "xml_url",
    ]
    with (output_dir / "sp500_summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=summary_fields)
        writer.writeheader()
        for r in analyzed:
            row = {k: r.get(k, "") for k in summary_fields}
            row["alert_reasons"] = "; ".join(r.get("alert_reasons") or [])
            writer.writerow(row)

    alerts = [r for r in analyzed if r["status"] == "ALERT"]
    warnings = [r for r in analyzed if r["status"] == "WARNING"]
    normals = [r for r in analyzed if r["status"] == "NORMAL"]

    md = [
        f"# S&P 500 SEC {form_upper} Zipf's Law Scan Report",
        "",
        f"- **Total Processed:** {len(records)}",
        f"- **Analyzed:** {len(analyzed)} (`ALERT`: **{len(alerts)}**, `WARNING`: **{len(warnings)}**, `NORMAL`: **{len(normals)}**)",
        f"- **Errors / Skipped:** {len(errors)}",
        "",
        "## Ranked Results (Highest Anomaly Score First)",
        "",
        "| Ticker | Company | Sector | Filing Date | Facts (N) | Zipf `s` | `R²` | MAD | KS | `ρ` | Score | Status |",
        "|--------|---------|--------|-------------|----------:|---------:|-----:|------:|-----:|-----:|------:|--------|",
    ]
    for r in analyzed:
        md.append(
            f"| **{r['symbol']}** | {r['name']} | {r['sector']} | {r['filing_date']} | "
            f"{r['sample_size']:,} | {r['zipf_exponent']:.3f} | {r['r_squared']:.3f} | "
            f"{r['mad']:.4f} | {r['ks_statistic']:.4f} | {r['spearman_rho']:.3f} | "
            f"{r['anomaly_score']:.1f} | **{r['status']}** |"
        )
    if errors:
        md.extend(["", "## Errors", ""])
        for e in errors:
            md.append(f"- **{e['symbol']}** ({e.get('name', '')}): {e['error']}")

    (output_dir / "sp500_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def run_sp500_pipeline(
    *,
    output_dir: str | Path = "sp500_output",
    form: str = "10-K",
    urls_only: bool = False,
    limit: int | None = None,
    tickers: list[str] | None = None,
    refresh_sp500: bool = False,
    resume: bool = False,
    monetary_only: bool = False,
    deduplicate: bool = True,
    charts: str = "flagged",
    thresholds: AlertThresholds | None = None,
    user_agent: str | None = None,
    log_stream: TextIO = sys.stderr,
) -> list[dict]:
    """Run the automated S&P 500 SEC 10-K XML resolver and Zipf's Law scanner."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    charts_dir = out_path / "charts"

    constituents = load_sp500_constituents(refresh=refresh_sp500, user_agent=user_agent)
    if tickers:
        wanted = {t.strip().upper() for t in tickers if t.strip()}
        constituents = [c for c in constituents if c.symbol in wanted or c.symbol.replace(".", "-") in wanted]
    if limit is not None and limit > 0:
        constituents = constituents[:limit]

    # Resume from existing checkpoint if requested
    existing_by_symbol: dict[str, dict] = {}
    checkpoint_file = out_path / "sp500_results.json"
    if resume and checkpoint_file.is_file():
        try:
            prev = json.loads(checkpoint_file.read_text(encoding="utf-8"))
            for item in prev:
                if item.get("symbol") and not item.get("error"):
                    if urls_only or item.get("status"):
                        existing_by_symbol[item["symbol"]] = item
        except (OSError, json.JSONDecodeError):
            pass

    print(f"Loading SEC official ticker-to-CIK map...", file=log_stream)
    ticker_map = load_sec_ticker_map(user_agent=user_agent)

    records: list[dict] = []
    cik_cache: dict[str, tuple[ResolvedFiling, dict | None]] = {}
    total = len(constituents)

    for idx, c in enumerate(constituents, 1):
        if c.symbol in existing_by_symbol:
            records.append(existing_by_symbol[c.symbol])
            print(f"[{idx}/{total}] {c.symbol}: skipped (resumed from checkpoint)", file=log_stream)
            continue

        base = {
            "symbol": c.symbol,
            "name": c.name,
            "sector": c.sector,
            "sub_industry": c.sub_industry,
            "cik": c.cik,
        }

        try:
            # Resolve CIK first so dual-class shares (e.g. GOOG/GOOGL) reuse cached filing
            cik_resolved = c.cik or ticker_map.get(c.symbol) or ticker_map.get(c.symbol.replace(".", "-"))
            if cik_resolved and cik_resolved in cik_cache:
                resolved, cached_analysis = cik_cache[cik_resolved]
            else:
                resolved = resolve_latest_filing_xml(
                    c.symbol,
                    form=form,
                    cik_hint=c.cik or None,
                    ticker_map=ticker_map,
                    user_agent=user_agent,
                )
                cached_analysis = None

            rec = {
                **base,
                "cik": resolved.cik,
                "form": resolved.form,
                "filing_date": resolved.filing_date,
                "report_date": resolved.report_date,
                "accession_number": resolved.accession_number,
                "xml_url": resolved.xml_url,
            }

            if urls_only:
                cik_cache[resolved.cik] = (resolved, None)
                records.append(rec)
                print(f"[{idx}/{total}] {c.symbol}: {resolved.form} ({resolved.filing_date}) -> {resolved.xml_url}", file=log_stream)
            else:
                if cached_analysis is not None:
                    rec.update(cached_analysis)
                    print(
                        f"[{idx}/{total}] {c.symbol}: {rec['status']} (score={rec['anomaly_score']:.1f}, reused CIK {resolved.cik})",
                        file=log_stream,
                    )
                else:
                    doc = fetch_sec_xml(resolved.xml_url, user_agent=user_agent)
                    filing = parse_xbrl_xml(
                        doc.content,
                        source=doc.resolved_url,
                        monetary_only=monetary_only,
                        deduplicate=deduplicate,
                    )
                    if not filing.ticker:
                        filing.ticker = c.symbol
                    report = analyze_zipf(filing.magnitudes, thresholds=thresholds)
                    analysis_fields = {
                        "sample_size": report.sample_size,
                        "zipf_exponent": report.zipf_exponent,
                        "r_squared": report.r_squared,
                        "mad": report.mad,
                        "ks_statistic": report.ks_statistic,
                        "total_variation_distance": report.total_variation_distance,
                        "jensen_shannon_divergence": report.jensen_shannon_divergence,
                        "chi_squared": report.chi_squared,
                        "chi_squared_p_value": report.chi_squared_p_value,
                        "spearman_rho": report.spearman_rho,
                        "anomaly_score": report.anomaly_score,
                        "status": report.alert_level.value,
                        "alert_reasons": report.alert_reasons,
                        "warnings": report.warnings,
                    }
                    rec.update(analysis_fields)
                    cik_cache[resolved.cik] = (resolved, analysis_fields)

                    should_chart = (
                        charts == "all"
                        or (charts == "flagged" and report.alert_level in (AlertLevel.WARNING, AlertLevel.ALERT))
                    )
                    if should_chart:
                        chart_path = charts_dir / f"{c.symbol.lower()}_{form.lower()}_zipf.svg"
                        save_zipf_svg(report, chart_path, filing=filing)
                        rec["chart"] = str(chart_path)

                    print(
                        f"[{idx}/{total}] {c.symbol}: {report.alert_level.value} "
                        f"(score={report.anomaly_score:.1f}, s={report.zipf_exponent:.3f}, MAD={report.mad:.4f}, N={report.sample_size})",
                        file=log_stream,
                    )
                records.append(rec)

        except (EdgarResolveError, SecFetchError, XbrlParseError, ValueError) as exc:
            rec = {**base, "error": str(exc)}
            records.append(rec)
            print(f"[{idx}/{total}] {c.symbol}: ERROR - {exc}", file=log_stream)

        # Checkpoint periodically (and on final item)
        if idx % 10 == 0 or idx == total:
            _write_outputs(out_path, records, urls_only=urls_only, form=form)

    _write_outputs(out_path, records, urls_only=urls_only, form=form)
    return records
