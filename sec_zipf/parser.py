"""XBRL XML (and Inline XBRL) numeric fact extractor for SEC 10-K / 10-Q filings."""

from __future__ import annotations

import collections
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

XSI_NIL_ATTR = "{http://www.w3.org/2001/XMLSchema-instance}nil"
_NUM_CLEAN_RE = re.compile(r"[,\s$]")

_DEI_METADATA_MAP = {
    "EntityRegistrantName": "entity_name",
    "EntityCentralIndexKey": "cik",
    "DocumentType": "form_type",
    "DocumentPeriodEndDate": "period_end_date",
    "DocumentFiscalYearFocus": "fiscal_year",
    "DocumentFiscalPeriodFocus": "fiscal_period",
    "TradingSymbol": "ticker",
}


class XbrlParseError(ValueError):
    """Raised when an XML filing cannot be parsed."""


@dataclass(frozen=True)
class NumericFact:
    """A single numeric fact extracted from an SEC XBRL filing."""

    tag: str
    value: float
    unit: str
    context_ref: str
    decimals: str | None = None

    @property
    def magnitude(self) -> float:
        return abs(self.value)


@dataclass
class FilingData:
    """Parsed metadata and extracted numeric facts from an SEC filing."""

    source: str = ""
    entity_name: str = "Unknown Entity"
    cik: str = ""
    form_type: str = ""
    period_end_date: str = ""
    fiscal_year: str = ""
    fiscal_period: str = ""
    ticker: str = ""
    facts: list[NumericFact] = field(default_factory=list)
    total_raw_numeric_elements: int = 0
    zero_values_excluded: int = 0
    duplicates_excluded: int = 0
    unit_counts: dict[str, int] = field(default_factory=dict)

    @property
    def magnitudes(self) -> list[float]:
        return [f.magnitude for f in self.facts]


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    if ":" in tag:
        return tag.rsplit(":", 1)[1]
    return tag


def _is_monetary_unit(unit_ref: str) -> bool:
    u = unit_ref.lower()
    if "share" in u or "pure" in u or "number" in u or "ratio" in u or "percent" in u:
        return False
    return any(
        token in u
        for token in ("usd", "eur", "gbp", "jpy", "cad", "chf", "cny", "aud", "iso4217", "currency")
    )


def _parse_float(text: str) -> float | None:
    cleaned = _NUM_CLEAN_RE.sub("", text.strip())
    if not cleaned or cleaned in ("-", "--", "—", "N/A"):
        return None
    try:
        val = float(cleaned)
    except ValueError:
        return None
    if not math.isfinite(val):
        return None
    return val


def parse_xbrl_xml(
    xml_bytes: bytes,
    *,
    source: str = "",
    monetary_only: bool = False,
    deduplicate: bool = True,
) -> FilingData:
    """Parse an SEC XBRL instance XML (or Inline XBRL XHTML) into numeric facts.

    Args:
        xml_bytes: Raw UTF-8/ASCII XML bytes.
        source: Optional source URL or file path for reporting.
        monetary_only: If True, keep only monetary currency facts (e.g. USD)
            and exclude share counts, ratios, and per-share values.
        deduplicate: If True, drop exact duplicate `(tag, contextRef, unitRef, value)`
            tuples that occasionally appear in filings.
    """
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise XbrlParseError(f"Failed to parse XML from {source or 'input'}: {exc}") from exc

    filing = FilingData(source=source)
    seen: set[tuple[str, str, str, float]] = set()
    unit_counter: collections.Counter[str] = collections.Counter()

    # Support both standard XBRL instance XML (direct children of <xbrl>) and
    # Inline XBRL (<ix:nonFraction> nested inside XHTML).
    is_ixbrl = _local_name(root.tag).lower() == "html"

    for elem in root.iter():
        lname = _local_name(elem.tag)

        # Capture DEI metadata if present
        if lname in _DEI_METADATA_MAP and elem.text and elem.text.strip():
            attr_name = _DEI_METADATA_MAP[lname]
            current = getattr(filing, attr_name)
            if not current or current == "Unknown Entity":
                setattr(filing, attr_name, elem.text.strip())

        if is_ixbrl:
            if lname != "nonFraction":
                continue
            unit_ref = elem.attrib.get("unitRef", "")
            context_ref = elem.attrib.get("contextRef", "")
            fact_name = elem.attrib.get("name", lname)
            raw_text = "".join(elem.itertext()).strip()
            scale_attr = elem.attrib.get("scale")
            sign_attr = elem.attrib.get("sign")
        else:
            if "unitRef" not in elem.attrib:
                continue
            if elem.attrib.get(XSI_NIL_ATTR, "").lower() == "true":
                continue
            unit_ref = elem.attrib["unitRef"]
            context_ref = elem.attrib.get("contextRef", "")
            fact_name = lname
            raw_text = (elem.text or "").strip()
            scale_attr = None
            sign_attr = None

        if not raw_text:
            continue

        val = _parse_float(raw_text)
        if val is None:
            continue

        if scale_attr:
            try:
                val *= 10 ** int(scale_attr)
            except ValueError:
                pass
        if sign_attr == "-":
            val = -abs(val)

        filing.total_raw_numeric_elements += 1

        if val == 0.0:
            filing.zero_values_excluded += 1
            continue

        if monetary_only and not _is_monetary_unit(unit_ref):
            continue

        key = (fact_name, context_ref, unit_ref, val)
        if deduplicate and key in seen:
            filing.duplicates_excluded += 1
            continue
        seen.add(key)

        unit_counter[unit_ref] += 1
        filing.facts.append(
            NumericFact(
                tag=fact_name,
                value=val,
                unit=unit_ref,
                context_ref=context_ref,
                decimals=elem.attrib.get("decimals"),
            )
        )

    filing.unit_counts = dict(unit_counter.most_common())
    return filing
