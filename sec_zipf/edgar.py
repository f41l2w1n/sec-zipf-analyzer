"""Automated SEC EDGAR ticker-to-CIK and latest 10-K/10-Q XBRL XML resolver."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from .fetcher import SecFetchError, download_url

SEC_COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_ARCHIVES_INDEX_URL = "https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/index.json"
SEC_ARCHIVES_FILE_URL = "https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{filename}"

_NON_INSTANCE_XML_RE = re.compile(
    r"(_cal\.xml|_def\.xml|_lab\.xml|_pre\.xml|filingsummary\.xml|metalinks\.xml|^r\d+\.xml)$",
    re.IGNORECASE,
)


class EdgarResolveError(RuntimeError):
    """Raised when a ticker/CIK cannot be resolved to an XBRL XML filing."""


@dataclass(frozen=True)
class ResolvedFiling:
    """Metadata and direct XBRL XML URL for an SEC filing."""

    ticker: str
    entity_name: str
    cik: str
    form: str
    filing_date: str
    report_date: str
    accession_number: str
    xml_url: str

    def to_dict(self) -> dict:
        return asdict(self)


def normalize_cik(cik: str | int) -> str:
    """Normalize a CIK to a 10-digit zero-padded string."""
    digits = "".join(ch for ch in str(cik) if ch.isdigit())
    if not digits:
        raise EdgarResolveError(f"Invalid CIK: {cik!r}")
    return digits.zfill(10)


def load_sec_ticker_map(*, user_agent: str | None = None, timeout: float = 30.0) -> dict[str, str]:
    """Fetch SEC's official company_tickers.json and map UPPER ticker -> 10-digit CIK.

    Includes both dot and hyphen variants for dual-class tickers (e.g. BRK.B and BRK-B).
    """
    raw = download_url(SEC_COMPANY_TICKERS_URL, user_agent=user_agent, timeout=timeout)
    data = json.loads(raw.decode("utf-8"))
    mapping: dict[str, str] = {}
    for entry in data.values():
        ticker = str(entry.get("ticker", "")).strip().upper()
        cik_str = entry.get("cik_str")
        if not ticker or cik_str is None:
            continue
        cik = normalize_cik(cik_str)
        mapping[ticker] = cik
        if "-" in ticker:
            mapping.setdefault(ticker.replace("-", "."), cik)
        if "." in ticker:
            mapping.setdefault(ticker.replace(".", "-"), cik)
    return mapping


def select_instance_xml(index_items: list[dict]) -> str | None:
    """Choose the primary XBRL instance XML filename from an EDGAR index.json item list."""
    # 1. Preferred: SEC's extracted Inline XBRL instance XML (*_htm.xml)
    htm_xmls = [
        item for item in index_items
        if str(item.get("name", "")).lower().endswith("_htm.xml")
    ]
    if htm_xmls:
        # Pick the largest if multiple exist
        htm_xmls.sort(key=lambda it: int(it.get("size") or 0), reverse=True)
        return str(htm_xmls[0]["name"])

    # 2. Fallback: classic XBRL instance XML (not linkbase, FilingSummary, or R*.xml)
    candidates = []
    for item in index_items:
        name = str(item.get("name", ""))
        if not name.lower().endswith(".xml"):
            continue
        if _NON_INSTANCE_XML_RE.search(name):
            continue
        candidates.append(item)
    if candidates:
        candidates.sort(key=lambda it: int(it.get("size") or 0), reverse=True)
        return str(candidates[0]["name"])

    return None


def resolve_latest_filing_xml(
    ticker_or_cik: str,
    *,
    form: str = "10-K",
    cik_hint: str | None = None,
    ticker_map: dict[str, str] | None = None,
    user_agent: str | None = None,
    timeout: float = 30.0,
) -> ResolvedFiling:
    """Resolve a stock ticker or CIK to its latest 10-K (or 10-Q) XBRL XML URL on SEC EDGAR."""
    token = ticker_or_cik.strip().upper()
    cik: str | None = None

    if cik_hint and "".join(ch for ch in str(cik_hint) if ch.isdigit()):
        cik = normalize_cik(cik_hint)
    elif token.isdigit():
        cik = normalize_cik(token)
    else:
        tmap = ticker_map if ticker_map is not None else load_sec_ticker_map(user_agent=user_agent, timeout=timeout)
        cik = tmap.get(token) or tmap.get(token.replace(".", "-")) or tmap.get(token.replace("-", "."))

    if not cik:
        raise EdgarResolveError(f"Could not resolve ticker/CIK {ticker_or_cik!r} via SEC EDGAR.")

    sub_url = SEC_SUBMISSIONS_URL.format(cik=cik)
    try:
        sub_raw = download_url(sub_url, user_agent=user_agent, timeout=timeout)
    except SecFetchError as exc:
        raise EdgarResolveError(f"Failed fetching submissions for {token} (CIK {cik}): {exc}") from exc

    sub = json.loads(sub_raw.decode("utf-8"))
    entity_name = str(sub.get("name") or token)
    recent = sub.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    accessions = recent.get("accessionNumber", [])
    filing_dates = recent.get("filingDate", [])
    report_dates = recent.get("reportDate", [])

    target_form = form.strip().upper()
    accepted_forms = (target_form, f"{target_form}/A")

    # Prefer exact form match first, then amended form if no base form is found
    match_idx: int | None = None
    for desired in accepted_forms:
        for i, f in enumerate(forms):
            if str(f).strip().upper() == desired:
                match_idx = i
                break
        if match_idx is not None:
            break

    if match_idx is None:
        raise EdgarResolveError(f"No recent {target_form} filing found for {token} (CIK {cik}).")

    acc = str(accessions[match_idx])
    acc_nodash = acc.replace("-", "")
    f_form = str(forms[match_idx])
    f_date = str(filing_dates[match_idx]) if match_idx < len(filing_dates) else ""
    r_date = str(report_dates[match_idx]) if match_idx < len(report_dates) else ""
    cik_int = str(int(cik))

    idx_url = SEC_ARCHIVES_INDEX_URL.format(cik_int=cik_int, acc_nodash=acc_nodash)
    try:
        idx_raw = download_url(idx_url, user_agent=user_agent, timeout=timeout)
    except SecFetchError as exc:
        raise EdgarResolveError(f"Failed fetching filing index for {token} ({acc}): {exc}") from exc

    idx_data = json.loads(idx_raw.decode("utf-8"))
    items = idx_data.get("directory", {}).get("item", [])
    xml_name = select_instance_xml(items)
    if not xml_name:
        raise EdgarResolveError(f"No XBRL instance XML found in {token} {f_form} ({acc}).")

    xml_url = SEC_ARCHIVES_FILE_URL.format(cik_int=cik_int, acc_nodash=acc_nodash, filename=xml_name)
    return ResolvedFiling(
        ticker=token,
        entity_name=entity_name,
        cik=cik,
        form=f_form,
        filing_date=f_date,
        report_date=r_date,
        accession_number=acc,
        xml_url=xml_url,
    )
