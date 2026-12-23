"""SEC EDGAR XML fetcher with compliant User-Agent and rate limiting."""

from __future__ import annotations

import gzip
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

DEFAULT_USER_AGENT = "SecZipfAnalyzer/1.0 (sec-zipf-analyzer@example.com)"
_LAST_REQUEST_TIME: float = 0.0
_MIN_INTERVAL_SECONDS: float = 0.15


class SecFetchError(RuntimeError):
    """Raised when fetching an SEC filing XML fails."""


@dataclass(frozen=True)
class FetchedDocument:
    """Raw document bytes and resolved source metadata."""

    source: str
    resolved_url: str
    content: bytes
    is_local: bool


def _respect_rate_limit() -> None:
    global _LAST_REQUEST_TIME
    now = time.monotonic()
    elapsed = now - _LAST_REQUEST_TIME
    if elapsed < _MIN_INTERVAL_SECONDS:
        time.sleep(_MIN_INTERVAL_SECONDS - elapsed)
    _LAST_REQUEST_TIME = time.monotonic()


def _download_bytes(url: str, user_agent: str, timeout: float) -> bytes:
    _respect_rate_limit()
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept-Encoding": "gzip, deflate",
            "Accept": "application/xml, text/xml, application/xhtml+xml, text/html, */*",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            encoding = (resp.headers.get("Content-Encoding") or "").lower()
            if "gzip" in encoding or raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            return raw
    except urllib.error.HTTPError as exc:
        raise SecFetchError(
            f"HTTP {exc.code} fetching {url}: {exc.reason}. "
            "Ensure the URL is a valid SEC EDGAR document and User-Agent is set."
        ) from exc
    except urllib.error.URLError as exc:
        raise SecFetchError(f"Network error fetching {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise SecFetchError(f"Timed out after {timeout}s fetching {url}") from exc


def resolve_user_agent(user_agent: str | None = None) -> str:
    """Resolve SEC-compliant User-Agent from argument, env var, or default."""
    return user_agent or os.environ.get("SEC_USER_AGENT") or DEFAULT_USER_AGENT


def download_url(url: str, *, user_agent: str | None = None, timeout: float = 30.0) -> bytes:
    """Download raw bytes from a URL with rate limiting, User-Agent, and gzip support."""
    return _download_bytes(url, resolve_user_agent(user_agent), timeout)


def fetch_sec_xml(
    source: str,
    *,
    user_agent: str | None = None,
    timeout: float = 30.0,
) -> FetchedDocument:
    """Fetch an SEC 10-K/10-Q XML document from a URL or local file path.

    If a URL points to an Inline XBRL `.htm` file on sec.gov (e.g.
    `.../aapl-20260926.htm`), this function first attempts to fetch the
    SEC-extracted XBRL instance XML (`.../aapl-20260926_htm.xml`), falling back
    to the original URL if not found.
    """
    parsed = urllib.parse.urlparse(source)
    if parsed.scheme in ("http", "https"):
        ua = resolve_user_agent(user_agent)

        # Auto-resolve Inline XBRL .htm -> _htm.xml on sec.gov when available.
        if parsed.path.lower().endswith((".htm", ".html")) and "sec.gov" in parsed.netloc.lower():
            stem = source[: source.rfind(".")]
            candidate_xml = f"{stem}_htm.xml"
            try:
                content = _download_bytes(candidate_xml, ua, timeout)
                return FetchedDocument(
                    source=source,
                    resolved_url=candidate_xml,
                    content=content,
                    is_local=False,
                )
            except SecFetchError:
                pass

        content = _download_bytes(source, ua, timeout)
        return FetchedDocument(
            source=source,
            resolved_url=source,
            content=content,
            is_local=False,
        )

    path = Path(source).expanduser().resolve()
    if not path.is_file():
        raise SecFetchError(f"Local file not found: {source}")
    return FetchedDocument(
        source=source,
        resolved_url=str(path),
        content=path.read_bytes(),
        is_local=True,
    )
