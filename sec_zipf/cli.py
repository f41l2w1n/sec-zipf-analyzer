"""Command-line interface for sec-zipf-analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .charts import save_zipf_svg
from .fetcher import SecFetchError, fetch_sec_xml
from .parser import XbrlParseError, parse_xbrl_xml
from .report import build_json_payload, format_json_report, format_terminal_report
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

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
