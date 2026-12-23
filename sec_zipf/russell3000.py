"""Automated Russell 3000 constituent loader (via SEC EDGAR NPORT-P) and 10-K/10-Q scanner.

Sources the official Russell 3000 equity holdings directly from Vanguard Russell 3000
ETF (VTHR, SEC Series S000030006) Form NPORT-P XML filings on sec.gov, maps each
constituent to its official SEC ticker and CIK via company_tickers.json, and runs
the deterministic Zipf's Law pipeline across latest 10-K or 10-Q XML filings.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from .charts import save_zipf_svg
from .edgar import (
    EdgarResolveError,
    ResolvedFiling,
    SEC_COMPANY_TICKERS_URL,
    load_sec_ticker_map,
    normalize_cik,
    resolve_latest_filing_xml,
)
from .fetcher import SecFetchError, download_url, fetch_sec_xml
from .parser import XbrlParseError, parse_xbrl_xml
from .zipf import AlertLevel, AlertThresholds, analyze_zipf

VTHR_CIK_INT = "1021882"
VTHR_SERIES_ID = "S000030006"
SEC_EFTS_NPORT_URL = (
    f"https://efts.sec.gov/LATEST/search-index?q=%22{VTHR_SERIES_ID}%22&forms=NPORT-P&from=0&size=50"
)
BUNDLED_R3000_CSV = Path(__file__).resolve().parent.parent / "data" / "russell3000_constituents.csv"

_SLASH_QUAL_RE = re.compile(r"/[A-Za-z0-9\s\.\-]+$")
_SUFFIX_RE = re.compile(
    r"\b("
    r"incorporated|inc|corporation|corp|companies|company|cos|co|limited|ltd|plc|lp|llc|"
    r"nv|sa|se|ag|holdings|holding|group|international|intl|class [a-z]|the|"
    r"delaware|de|md|nj|ny|ca|tx|fl|oh|pa|va|ks|ma|il|ga|nc|wa|mn|mi|mo|ct|co|az|nv|ut|or|wi|in|tn|ky|la|ok|al|sc|ia|ar|ms|ne|id|hi|me|nh|ri|mt|wy|sd|nd|vt|ak|wv|nm|dc|"
    r"new"
    r")\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RussellConstituent:
    """A Russell 3000 equity constituent mapped to an SEC ticker and CIK."""

    symbol: str
    name: str
    cik: str
    cusip: str = ""
    val_usd: float = 0.0


def _norm_name(s: str) -> str:
    s = _SLASH_QUAL_RE.sub("", s.strip())
    s = s.lower().replace("'", "").replace("\u2019", "").replace("&", " and ").replace("/", " ")
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _core_name(s: str) -> str:
    s = _norm_name(s)
    s = _SUFFIX_RE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_russell3000_csv(text: str) -> list[RussellConstituent]:
    reader = csv.DictReader(io.StringIO(text))
    rows: list[RussellConstituent] = []
    for row in reader:
        sym = (row.get("Symbol") or row.get("symbol") or "").strip().upper()
        cik_raw = (row.get("CIK") or row.get("cik") or "").strip()
        if not sym or not cik_raw:
            continue
        cik = normalize_cik(cik_raw) if cik_raw.isdigit() else cik_raw
        val_raw = (row.get("ValUSD") or row.get("val_usd") or "0").strip()
        try:
            val_usd = float(val_raw)
        except ValueError:
            val_usd = 0.0
        rows.append(
            RussellConstituent(
                symbol=sym,
                name=(row.get("Name") or row.get("name") or sym).strip(),
                cik=cik,
                cusip=(row.get("CUSIP") or row.get("cusip") or "").strip(),
                val_usd=val_usd,
            )
        )
    return rows


def fetch_russell3000_constituents(
    *,
    save_to: Path | None = None,
    user_agent: str | None = None,
    timeout: float = 30.0,
) -> list[RussellConstituent]:
    """Fetch the latest Russell 3000 equity holdings from SEC EDGAR (VTHR NPORT-P)
    and map them to official SEC tickers and CIKs.
    """
    efts_raw = download_url(SEC_EFTS_NPORT_URL, user_agent=user_agent, timeout=timeout)
    efts = json.loads(efts_raw.decode("utf-8"))
    hits = efts.get("hits", {}).get("hits", [])
    if not hits:
        raise EdgarResolveError("Could not locate VTHR Form NPORT-P filings on SEC EDGAR.")

    hits.sort(key=lambda h: h.get("_source", {}).get("file_date", ""), reverse=True)
    doc_id = hits[0]["_id"]
    acc, fname = doc_id.split(":", 1)
    nport_url = f"https://www.sec.gov/Archives/edgar/data/{VTHR_CIK_INT}/{acc.replace('-', '')}/{fname}"
    nport_raw = download_url(nport_url, user_agent=user_agent, timeout=timeout)
    root = ET.fromstring(nport_raw)

    # Load SEC official company_tickers.json for exact/core name -> (ticker, cik, title)
    sec_raw = download_url(SEC_COMPANY_TICKERS_URL, user_agent=user_agent, timeout=timeout)
    sec_data = json.loads(sec_raw.decode("utf-8"))

    exact_map: dict[str, tuple[str, str, str]] = {}
    core_map: dict[str, tuple[str, str, str]] = {}
    for entry in sec_data.values():
        tk = str(entry.get("ticker", "")).strip().upper()
        cik_val = entry.get("cik_str")
        title = str(entry.get("title", "")).strip()
        if not tk or cik_val is None or not title:
            continue
        cik = normalize_cik(cik_val)
        exact_map.setdefault(_norm_name(title), (tk, cik, title))
        cn = _core_name(title)
        if cn:
            core_map.setdefault(cn, (tk, cik, title))

    by_cik: dict[str, RussellConstituent] = {}
    for item in root.iter():
        if not item.tag.endswith("}invstOrSec"):
            continue
        ns = {
            c.tag.rsplit("}", 1)[-1]: (c.text or "").strip()
            for c in item
            if c.text and c.text.strip()
        }
        if ns.get("assetCat") != "EC":
            continue
        issuer_name = ns.get("name", "")
        if not issuer_name:
            continue
        hit = exact_map.get(_norm_name(issuer_name)) or core_map.get(_core_name(issuer_name))
        if not hit:
            continue
        tk, cik, official_title = hit
        try:
            val_usd = float(ns.get("valUSD", "0") or 0.0)
        except ValueError:
            val_usd = 0.0
        cusip = ns.get("cusip", "")

        prev = by_cik.get(cik)
        if prev is None or val_usd > prev.val_usd:
            by_cik[cik] = RussellConstituent(
                symbol=tk,
                name=official_title,
                cik=cik,
                cusip=cusip,
                val_usd=val_usd,
            )

    constituents = sorted(by_cik.values(), key=lambda c: c.val_usd, reverse=True)

    if save_to is not None:
        save_to.parent.mkdir(parents=True, exist_ok=True)
        with save_to.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["Symbol", "Name", "CIK", "CUSIP", "ValUSD"])
            writer.writeheader()
            for c in constituents:
                writer.writerow(
                    {
                        "Symbol": c.symbol,
                        "Name": c.name,
                        "CIK": c.cik,
                        "CUSIP": c.cusip,
                        "ValUSD": f"{c.val_usd:.2f}",
                    }
                )
    return constituents


def load_russell3000_constituents(
    *,
    csv_path: str | Path | None = None,
    refresh: bool = False,
    user_agent: str | None = None,
) -> list[RussellConstituent]:
    """Load Russell 3000 constituents from local CSV, refreshing from SEC EDGAR if requested."""
    target = Path(csv_path) if csv_path else BUNDLED_R3000_CSV
    if refresh or not target.is_file():
        return fetch_russell3000_constituents(
            save_to=target if not csv_path else None,
            user_agent=user_agent,
        )
    return _parse_russell3000_csv(target.read_text(encoding="utf-8"))


def _write_r3000_outputs(
    output_dir: Path,
    records: list[dict],
    *,
    urls_only: bool,
    form: str = "10-K",
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    form_upper = form.strip().upper()
    form_slug = form_upper.lower().replace("-", "").replace("/", "")

    (output_dir / "russell3000_results.json").write_text(json.dumps(records, indent=2), encoding="utf-8")

    url_fields = ["symbol", "name", "cik", "form", "filing_date", "report_date", "xml_url", "error"]
    with (output_dir / f"russell3000_{form_slug}_urls.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=url_fields)
        writer.writeheader()
        for rec in records:
            writer.writerow({k: rec.get(k, "") for k in url_fields})

    urls_txt = [rec["xml_url"] for rec in records if rec.get("xml_url")]
    (output_dir / f"russell3000_{form_slug}_urls.txt").write_text(
        "\n".join(urls_txt) + ("\n" if urls_txt else ""),
        encoding="utf-8",
    )

    if urls_only:
        return

    analyzed = [r for r in records if r.get("status") in ("NORMAL", "WARNING", "ALERT")]
    errors = [r for r in records if r.get("error")]
    analyzed.sort(key=lambda r: float(r.get("anomaly_score", -1.0)), reverse=True)

    summary_fields = [
        "symbol",
        "name",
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
    with (output_dir / "russell3000_summary.csv").open("w", newline="", encoding="utf-8") as f:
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
        f"# Russell 3000 SEC {form_upper} Zipf's Law Scan Report",
        "",
        f"- **Total Processed:** {len(records)}",
        f"- **Analyzed:** {len(analyzed)} (`ALERT`: **{len(alerts)}**, `WARNING`: **{len(warnings)}**, `NORMAL`: **{len(normals)}**)",
        f"- **Errors / Skipped:** {len(errors)}",
        "",
        "## Ranked Results (Highest Anomaly Score First)",
        "",
        "| Ticker | Company | Filing Date | Facts (N) | Zipf `s` | `R²` | MAD | KS | `ρ` | Score | Status |",
        "|--------|---------|-------------|----------:|---------:|-----:|------:|-----:|-----:|------:|--------|",
    ]
    for r in analyzed:
        md.append(
            f"| **{r['symbol']}** | {r['name']} | {r['filing_date']} | "
            f"{r['sample_size']:,} | {r['zipf_exponent']:.3f} | {r['r_squared']:.3f} | "
            f"{r['mad']:.4f} | {r['ks_statistic']:.4f} | {r['spearman_rho']:.3f} | "
            f"{r['anomaly_score']:.1f} | **{r['status']}** |"
        )
    if errors:
        md.extend(["", "## Errors", ""])
        for e in errors:
            md.append(f"- **{e['symbol']}** ({e.get('name', '')}): {e['error']}")

    (output_dir / "russell3000_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def run_russell3000_pipeline(
    *,
    output_dir: str | Path = "russell3000_output",
    form: str = "10-K",
    urls_only: bool = False,
    limit: int | None = None,
    tickers: list[str] | None = None,
    refresh_constituents: bool = False,
    resume: bool = False,
    monetary_only: bool = False,
    deduplicate: bool = True,
    charts: str = "flagged",
    thresholds: AlertThresholds | None = None,
    user_agent: str | None = None,
    log_stream: TextIO = sys.stderr,
) -> list[dict]:
    """Run the automated Russell 3000 SEC 10-K / 10-Q XML resolver and Zipf scanner."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    charts_dir = out_path / "charts"

    constituents = load_russell3000_constituents(
        refresh=refresh_constituents,
        user_agent=user_agent,
    )
    if tickers:
        wanted = {t.strip().upper() for t in tickers if t.strip()}
        constituents = [
            c for c in constituents
            if c.symbol in wanted or c.symbol.replace(".", "-") in wanted or c.symbol.replace("-", ".") in wanted
        ]
    if limit is not None and limit > 0:
        constituents = constituents[:limit]

    existing_by_symbol: dict[str, dict] = {}
    checkpoint_file = out_path / "russell3000_results.json"
    if resume and checkpoint_file.is_file():
        try:
            prev = json.loads(checkpoint_file.read_text(encoding="utf-8"))
            for item in prev:
                if item.get("symbol") and not item.get("error"):
                    if urls_only or item.get("status"):
                        existing_by_symbol[item["symbol"]] = item
        except (OSError, json.JSONDecodeError):
            pass

    print("Loading SEC official ticker-to-CIK map...", file=log_stream)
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
            "cik": c.cik,
            "cusip": c.cusip,
        }

        try:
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
                print(
                    f"[{idx}/{total}] {c.symbol}: {resolved.form} ({resolved.filing_date}) -> {resolved.xml_url}",
                    file=log_stream,
                )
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

        if idx % 25 == 0 or idx == total:
            _write_r3000_outputs(out_path, records, urls_only=urls_only, form=form)

    _write_r3000_outputs(out_path, records, urls_only=urls_only, form=form)
    return records
