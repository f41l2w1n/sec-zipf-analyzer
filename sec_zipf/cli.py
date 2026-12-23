"""Command-line interface for sec-zipf-analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .charts import save_zipf_svg
from .edgar import EdgarResolveError, resolve_latest_filing_xml
from .fetcher import SecFetchError, fetch_sec_xml
from .parser import XbrlParseError, parse_xbrl_xml
from .report import build_json_payload, format_json_report, format_terminal_report
from .russell3000 import run_russell3000_pipeline
from .sp500 import run_sp500_pipeline
from .zipf import AlertLevel, AlertThresholds, analyze_zipf


def _build_thresholds(args: argparse.Namespace) -> AlertThresholds:
    defaults = AlertThresholds()
    return AlertThresholds(
        mad_warning=args.mad_warning if args.mad_warning is not None else defaults.mad_warning,
        mad_alert=args.mad_alert if args.mad_alert is not None else defaults.mad_alert,
        ks_warning=args.ks_warning if args.ks_warning is not None else defaults.ks_warning,
        ks_alert=args.ks_alert if args.ks_alert is not None else defaults.ks_alert,
        score_warning=args.score_warning if args.score_warning is not None else defaults.score_warning,
        score_alert=args.score_alert if args.score_alert is not None else defaults.score_alert,
    )


def _add_common_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--user-agent",
        default=None,
        help="SEC-compliant User-Agent header (or set SEC_USER_AGENT env var).",
    )
    p.add_argument(
        "--monetary-only",
        action="store_true",
        help="Analyze only monetary currency facts (e.g. USD) and exclude shares/ratios.",
    )
    p.add_argument(
        "--no-dedup",
        action="store_true",
        help="Do not deduplicate identical (tag, contextRef, unitRef, value) facts.",
    )
    p.add_argument("--mad-warning", type=float, default=None, help="Override MAD warning threshold.")
    p.add_argument("--mad-alert", type=float, default=None, help="Override MAD alert threshold.")
    p.add_argument("--ks-warning", type=float, default=None, help="Override KS warning threshold.")
    p.add_argument("--ks-alert", type=float, default=None, help="Override KS alert threshold.")
    p.add_argument("--score-warning", type=float, default=None, help="Override anomaly score warning threshold.")
    p.add_argument("--score-alert", type=float, default=None, help="Override anomaly score alert threshold.")


def _cmd_analyze(args: argparse.Namespace) -> int:
    try:
        doc = fetch_sec_xml(args.source, user_agent=args.user_agent)
        filing = parse_xbrl_xml(
            doc.content,
            source=doc.resolved_url,
            monetary_only=args.monetary_only,
            deduplicate=not args.no_dedup,
        )
        thresholds = _build_thresholds(args)
        report = analyze_zipf(filing.magnitudes, thresholds=thresholds)
    except (SecFetchError, XbrlParseError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.chart:
        save_zipf_svg(report, args.chart, filing=filing)

    if args.json_out:
        Path(args.json_out).write_text(format_json_report(report, filing), encoding="utf-8")

    if args.format == "json":
        print(format_json_report(report, filing))
    else:
        print(format_terminal_report(report, filing))

    if args.fail_on_alert and report.alert_level == AlertLevel.ALERT:
        return 2
    return 0


def _cmd_batch(args: argparse.Namespace) -> int:
    sources: list[str] = list(args.sources)
    if args.file:
        for line in Path(args.file).read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                sources.append(stripped)

    if not sources:
        print("Error: No SEC XML URLs or file paths provided.", file=sys.stderr)
        return 1

    thresholds = _build_thresholds(args)
    results = []
    any_alert = False
    chart_dir = Path(args.chart_dir) if args.chart_dir else None

    for idx, src in enumerate(sources, 1):
        try:
            doc = fetch_sec_xml(src, user_agent=args.user_agent)
            filing = parse_xbrl_xml(
                doc.content,
                source=doc.resolved_url,
                monetary_only=args.monetary_only,
                deduplicate=not args.no_dedup,
            )
            report = analyze_zipf(filing.magnitudes, thresholds=thresholds)
            if report.alert_level == AlertLevel.ALERT:
                any_alert = True
            if chart_dir:
                slug = (filing.ticker or filing.cik or f"filing_{idx}").lower().replace(" ", "_")
                save_zipf_svg(report, chart_dir / f"{slug}_zipf.svg", filing=filing)
            results.append(build_json_payload(report, filing))
            if args.format == "text":
                print(format_terminal_report(report, filing))
        except (SecFetchError, XbrlParseError, ValueError) as exc:
            print(f"Error processing {src}: {exc}", file=sys.stderr)
            results.append({"source": src, "error": str(exc)})

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(results, indent=2), encoding="utf-8")

    if args.format == "json":
        print(json.dumps(results, indent=2))

    if args.fail_on_alert and any_alert:
        return 2
    return 0


def _cmd_resolve(args: argparse.Namespace) -> int:
    try:
        resolved = resolve_latest_filing_xml(
            args.ticker,
            form=args.form,
            user_agent=args.user_agent,
        )
    except (EdgarResolveError, SecFetchError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not args.analyze:
        if args.format == "json":
            print(json.dumps(resolved.to_dict(), indent=2))
        else:
            print(resolved.xml_url)
        return 0

    try:
        doc = fetch_sec_xml(resolved.xml_url, user_agent=args.user_agent)
        filing = parse_xbrl_xml(
            doc.content,
            source=doc.resolved_url,
            monetary_only=args.monetary_only,
            deduplicate=not args.no_dedup,
        )
        if not filing.ticker:
            filing.ticker = resolved.ticker
        thresholds = _build_thresholds(args)
        report = analyze_zipf(filing.magnitudes, thresholds=thresholds)
    except (SecFetchError, XbrlParseError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.chart:
        save_zipf_svg(report, args.chart, filing=filing)
    if args.json_out:
        Path(args.json_out).write_text(format_json_report(report, filing), encoding="utf-8")

    if args.format == "json":
        print(format_json_report(report, filing))
    else:
        print(format_terminal_report(report, filing))

    if args.fail_on_alert and report.alert_level == AlertLevel.ALERT:
        return 2
    return 0


def _cmd_sp500(args: argparse.Namespace) -> int:
    thresholds = _build_thresholds(args)
    tickers = [t.strip() for t in args.tickers.split(",")] if args.tickers else None
    try:
        records = run_sp500_pipeline(
            output_dir=args.output_dir,
            form=args.form,
            urls_only=args.urls_only,
            limit=args.limit,
            tickers=tickers,
            refresh_sp500=args.refresh_sp500,
            resume=args.resume,
            monetary_only=args.monetary_only,
            deduplicate=not args.no_dedup,
            charts=args.charts,
            thresholds=thresholds,
            user_agent=args.user_agent,
        )
    except (EdgarResolveError, SecFetchError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    alerts = [r for r in records if r.get("status") == "ALERT"]
    warnings = [r for r in records if r.get("status") == "WARNING"]
    errors = [r for r in records if r.get("error")]
    print(
        f"S&P 500 run complete: {len(records)} processed "
        f"(ALERT={len(alerts)}, WARNING={len(warnings)}, errors={len(errors)}). "
        f"Outputs saved to {Path(args.output_dir).resolve()}"
    )
    if args.fail_on_alert and alerts:
        return 2
    return 0


def _cmd_russell3000(args: argparse.Namespace) -> int:
    thresholds = _build_thresholds(args)
    tickers = [t.strip() for t in args.tickers.split(",")] if args.tickers else None
    try:
        records = run_russell3000_pipeline(
            output_dir=args.output_dir,
            form=args.form,
            urls_only=args.urls_only,
            limit=args.limit,
            tickers=tickers,
            refresh_constituents=args.refresh_russell3000,
            resume=args.resume,
            monetary_only=args.monetary_only,
            deduplicate=not args.no_dedup,
            charts=args.charts,
            thresholds=thresholds,
            user_agent=args.user_agent,
        )
    except (EdgarResolveError, SecFetchError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    alerts = [r for r in records if r.get("status") == "ALERT"]
    warnings = [r for r in records if r.get("status") == "WARNING"]
    errors = [r for r in records if r.get("error")]
    print(
        f"Russell 3000 run complete: {len(records)} processed "
        f"(ALERT={len(alerts)}, WARNING={len(warnings)}, errors={len(errors)}). "
        f"Outputs saved to {Path(args.output_dir).resolve()}"
    )
    if args.fail_on_alert and alerts:
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sec-zipf",
        description="Deterministic Zipf's Law forensic analyzer for SEC 10-K / 10-Q XBRL XML filings.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_analyze = sub.add_parser("analyze", help="Analyze a single SEC 10-K/10-Q XML URL or local file.")
    p_analyze.add_argument("source", help="SEC EDGAR XML URL (or local .xml file path).")
    p_analyze.add_argument("--format", choices=("text", "json"), default="text", help="Stdout output format.")
    p_analyze.add_argument("--json-out", default=None, help="Write full JSON report to this path.")
    p_analyze.add_argument("--chart", default=None, help="Write SVG distribution & log-log chart to this path.")
    p_analyze.add_argument(
        "--fail-on-alert",
        action="store_true",
        help="Exit with code 2 if the filing triggers an ALERT.",
    )
    _add_common_flags(p_analyze)
    p_analyze.set_defaults(func=_cmd_analyze)

    p_batch = sub.add_parser("batch", help="Analyze multiple SEC 10-K/10-Q XML URLs or local files.")
    p_batch.add_argument("sources", nargs="*", help="One or more SEC XML URLs or local paths.")
    p_batch.add_argument("--file", default=None, help="Text file with one URL/path per line.")
    p_batch.add_argument("--format", choices=("text", "json"), default="text", help="Stdout output format.")
    p_batch.add_argument("--json-out", default=None, help="Write combined JSON results to this path.")
    p_batch.add_argument("--chart-dir", default=None, help="Directory to save per-filing SVG charts.")
    p_batch.add_argument(
        "--fail-on-alert",
        action="store_true",
        help="Exit with code 2 if any filing triggers an ALERT.",
    )
    _add_common_flags(p_batch)
    p_batch.set_defaults(func=_cmd_batch)

    p_resolve = sub.add_parser("resolve", help="Resolve a ticker or CIK to its latest 10-K/10-Q XBRL XML URL.")
    p_resolve.add_argument("ticker", help="Stock ticker (e.g. AAPL, BRK.B) or SEC CIK.")
    p_resolve.add_argument("--form", default="10-K", help="SEC form type (default: 10-K; e.g. 10-Q).")
    p_resolve.add_argument("--analyze", action="store_true", help="Immediately run Zipf analysis on the resolved XML.")
    p_resolve.add_argument("--format", choices=("text", "json"), default="text", help="Stdout output format.")
    p_resolve.add_argument("--json-out", default=None, help="Write full JSON report to this path (with --analyze).")
    p_resolve.add_argument("--chart", default=None, help="Write SVG chart to this path (with --analyze).")
    p_resolve.add_argument("--fail-on-alert", action="store_true", help="Exit with code 2 on ALERT (with --analyze).")
    _add_common_flags(p_resolve)
    p_resolve.set_defaults(func=_cmd_resolve)

    p_sp500 = sub.add_parser("sp500", help="Automate resolving & scanning latest 10-K XMLs for the S&P 500.")
    p_sp500.add_argument("--output-dir", default="sp500_output", help="Directory for manifests, reports, and charts.")
    p_sp500.add_argument("--form", default="10-K", help="SEC form type (default: 10-K).")
    p_sp500.add_argument("--urls-only", action="store_true", help="Only resolve & save latest 10-K XML URLs without running Zipf analysis.")
    p_sp500.add_argument("--limit", type=int, default=None, help="Process only the first N S&P 500 companies.")
    p_sp500.add_argument("--tickers", default=None, help="Comma-separated subset of S&P 500 tickers (e.g. AAPL,MSFT,NVDA).")
    p_sp500.add_argument("--refresh-sp500", action="store_true", help="Re-download the live S&P 500 constituent list.")
    p_sp500.add_argument("--resume", action="store_true", help="Resume from existing sp500_results.json checkpoint in --output-dir.")
    p_sp500.add_argument("--charts", choices=("flagged", "all", "none"), default="flagged", help="Which filings get SVG charts (default: flagged).")
    p_sp500.add_argument("--fail-on-alert", action="store_true", help="Exit with code 2 if any filing triggers an ALERT.")
    _add_common_flags(p_sp500)
    p_sp500.set_defaults(func=_cmd_sp500)

    p_r3k = sub.add_parser("russell3000", help="Automate resolving & scanning latest 10-K/10-Q XMLs for the Russell 3000.")
    p_r3k.add_argument("--output-dir", default="russell3000_output", help="Directory for manifests, reports, and charts.")
    p_r3k.add_argument("--form", default="10-K", help="SEC form type (default: 10-K; e.g. 10-Q).")
    p_r3k.add_argument("--urls-only", action="store_true", help="Only resolve & save latest XML URLs without running Zipf analysis.")
    p_r3k.add_argument("--limit", type=int, default=None, help="Process only the first N Russell 3000 companies (sorted by ETF weight).")
    p_r3k.add_argument("--tickers", default=None, help="Comma-separated subset of Russell 3000 tickers.")
    p_r3k.add_argument("--refresh-russell3000", action="store_true", help="Re-download latest VTHR NPORT-P holdings from SEC EDGAR.")
    p_r3k.add_argument("--resume", action="store_true", help="Resume from existing russell3000_results.json checkpoint in --output-dir.")
    p_r3k.add_argument("--charts", choices=("flagged", "all", "none"), default="flagged", help="Which filings get SVG charts (default: flagged).")
    p_r3k.add_argument("--fail-on-alert", action="store_true", help="Exit with code 2 if any filing triggers an ALERT.")
    _add_common_flags(p_r3k)
    p_r3k.set_defaults(func=_cmd_russell3000)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
