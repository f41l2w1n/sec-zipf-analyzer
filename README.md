# sec-zipf-analyzer

A **100% deterministic, zero-AI, zero-dependency** Python tool that fetches SEC EDGAR `10-K` and `10-Q` filings in XBRL XML format, extracts all reported numeric facts, tests their distribution against **Zipf's Law**, measures deviation across multiple statistical metrics, renders SVG charts, and raises calibrated alerts for potential accounting anomalies.

## Features

- **Automated SEC EDGAR Fetching**: Accepts any SEC EDGAR XBRL XML URL (e.g., `*_htm.xml`), Inline XBRL `.htm` URL (auto-resolving to `*_htm.xml` when available), or local `.xml` file. Handles SEC-compliant `User-Agent`, gzip compression, and polite rate limiting automatically.
- **Deterministic XBRL Extraction**: Parses numeric facts (`unitRef` / `contextRef`), extracts DEI filing metadata (entity name, CIK, form type, period end date, ticker), filters out `xsi:nil` and zero values, deduplicates repeated fact tuples, and optionally restricts to monetary currency facts (`--monetary-only`).
- **Zipf's Law Statistical Engine**:
  - Leading-digit distribution ($d = 1 \dots 9$) vs theoretical Zipf's Law $P_{\text{Zipf}}(d) = \frac{1/d}{H_9}$ where $H_9 = \sum_{k=1}^9 \frac{1}{k} \approx 2.829$.
  - Estimated Zipf exponent $s$ via OLS regression on $(\log_{10} r, \log_{10} f_r)$ and log-log $R^2$.
  - **Mean Absolute Deviation (MAD)**, **Kolmogorov-Smirnov (KS)** max CDF distance, **Total Variation Distance (TVD)**, **Jensen-Shannon Divergence (JSD)**, **Chi-Squared** ($\text{df}=8$) with exact upper-tail $p$-value, **Spearman rank correlation ($\rho$)**, and per-digit $z$-scores.
  - Secondary **2-significant-digit mantissa (10–99)** rank-frequency Zipf fit to surface artificial round-number clustering.
- **Calibrated Alerting**: Produces a `0–100` Composite Anomaly Score and classifies filings as `NORMAL`, `WARNING`, or `ALERT` (with `--fail-on-alert` returning exit code `2` for automated pipelines).
- **Zero External Dependencies**: Uses only the Python 3.10+ standard library — including pure-Python SVG chart generation.

## Quick Start

```bash
# Run directly with Python 3.10+ (no pip install required)
python3 -m sec_zipf.cli analyze \
  "https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926_htm.xml" \
  --chart aapl_zipf.svg \
  --json-out aapl_report.json \
  --fail-on-alert
```

Or install as a CLI command:

```bash
pip install -e .
sec-zipf analyze "https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926_htm.xml"
```

### Batch Mode

```bash
python3 -m sec_zipf.cli batch \
  --file urls.txt \
  --chart-dir ./charts \
  --json-out ./batch_report.json \
  --fail-on-alert
```

### Resolve Any Ticker to Its Latest 10-K / 10-Q XML

```bash
# Print the latest 10-K XBRL XML URL for a ticker (supports dot/hyphen dual-class tickers like BRK.B)
python3 -m sec_zipf.cli resolve BRK.B

# Resolve AND immediately run Zipf analysis
python3 -m sec_zipf.cli resolve NVDA --analyze --chart nvda_zipf.svg
```

### Automated S&P 500 Pipeline

A snapshot of all **503 S&P 500 constituents** is bundled in `data/sp500_constituents.csv` (and can be refreshed live anytime with `--refresh-sp500`). The pipeline maps every ticker to its SEC CIK via SEC's official `company_tickers.json`, resolves the latest `10-K` (or `10-Q`) XBRL XML URL from EDGAR, deduplicates dual-class shares (e.g. `GOOG`/`GOOGL`), checkpoints progress for safe `--resume`, and generates ranked CSV/Markdown/JSON reports plus SVG charts for flagged filings:

```bash
# 1. Only build the manifest of latest 10-K XML URLs for the entire S&P 500:
python3 scripts/scan_sp500.py --urls-only --output-dir sp500_output

# 2. Full automated S&P 500 10-K Zipf scan (resumable if interrupted):
python3 scripts/scan_sp500.py --output-dir sp500_output --resume

# 3. Full automated S&P 500 10-Q Zipf scan (or --urls-only for just the 10-Q XML links):
python3 scripts/scan_sp500_10q.py --resume
python3 scripts/scan_sp500_10q.py --urls-only

# 4. Quick run on a subset or specific tickers:
python3 scripts/scan_sp500.py --tickers NVDA,AMZN,GOOG,GOOGL,BRK.B,META,TSLA --output-dir sp500_sample
python3 scripts/scan_sp500_10q.py --tickers AAPL,MSFT,NVDA,AMZN,JPM
```

Outputs written to `--output-dir`:
- `sp500_10k_urls.csv` / `sp500_10k_urls.txt` (or `sp500_10q_urls.*` for 10-Q scans) — resolved SEC XBRL XML URLs (`.txt` feeds directly into `sec-zipf batch --file`)
- `sp500_summary.md` & `sp500_summary.csv` — ranked results sorted by Anomaly Score descending
- `sp500_results.json` — full structured data and resume checkpoint
- `charts/` — SVG charts for flagged (`WARNING`/`ALERT`) filings (use `--charts all` for every company)

A manual GitHub Actions workflow is also included at `.github/workflows/sp500-scan.yml` so you can trigger scans directly from the GitHub Actions tab and download the generated reports as artifacts.

### Automated Russell 3000 Pipeline (`10-K` and `10-Q`)

Russell 3000 equity constituents are sourced directly from SEC EDGAR's official Form `NPORT-P` XML filing for the Vanguard Russell 3000 ETF (`VTHR`, Series `S000030006`), mapped to official SEC tickers and CIKs via `company_tickers.json`, and bundled in `data/russell3000_constituents.csv` (refreshable live anytime with `--refresh-russell3000`):

```bash
# Latest 10-K XML URLs only (fast manifest) or full resumable 10-K Zipf scan:
python3 scripts/scan_russell3000_10k.py --urls-only
python3 scripts/scan_russell3000_10k.py --resume

# Latest 10-Q XML URLs only or full resumable 10-Q Zipf scan:
python3 scripts/scan_russell3000_10q.py --urls-only
python3 scripts/scan_russell3000_10q.py --resume

# Subset by top-N ETF weight or specific tickers:
python3 scripts/scan_russell3000_10k.py --limit 100
python3 scripts/scan_russell3000_10q.py --tickers CROX,DUOL,RKLB,SOFI
```

Outputs are written to `russell3000_10k_output/` and `russell3000_10q_output/` (including `russell3000_10k_urls.{csv,txt}`, `russell3000_10q_urls.{csv,txt}`, ranked `russell3000_summary.{md,csv}`, `russell3000_results.json`, and `charts/`).

### SEC User-Agent

SEC EDGAR requires a descriptive `User-Agent` header. You can customize it via `--user-agent "MyApp/1.0 (you@domain.com)"` or the `SEC_USER_AGENT` environment variable.

## Alert Thresholds

Thresholds are empirically calibrated against audited Fortune 500 10-K filings versus synthetic fraud controls (uniform random fabrication and threshold-padded numbers):

| Metric | Ideal (Zipf $s=1$) | `NORMAL` | `WARNING` | `ALERT` |
|--------|---------------------|----------|-----------|---------|
| **MAD** (Mean Absolute Deviation) | `0.000` | `< 0.030` | `0.030 – 0.045` | `≥ 0.045` |
| **KS** (Max CDF Distance) | `0.000` | `< 0.120` | `0.120 – 0.180` | `≥ 0.180` |
| **Zipf Exponent ($s$)** | `1.000` | `0.65 – 1.35` | `0.50–0.65` or `1.35–1.55` | `< 0.50` or `> 1.55` |
| **Log-Log $R^2$** | `1.000` | `≥ 0.90` | `0.80 – 0.90` | `< 0.80` |
| **Spearman Rank $\rho$** | `1.000` | `≥ 0.75` | `0.55 – 0.75` | `< 0.55` |
| **Composite Anomaly Score** | `0.0` | `< 45.0` | `45.0 – 65.0` | `≥ 65.0` |

Individual digits with $|z| \ge 3.0$ and $|p_d - q_d| \ge 3\%$ are flagged in both the terminal table and SVG chart. All thresholds can be overridden via CLI flags or `AlertThresholds(...)`.

## Benchmark: 6 Public Company 10-K Filings + 2 Fraud Controls

Tested on six live SEC EDGAR 10-K XML filings across Technology, Retail, Banking, Energy, and Healthcare, plus two synthetic fraud controls (`examples/run_benchmark.py`):

| Ticker | Entity | Period End | Facts (N) | Zipf `s` | Log-Log `R²` | MAD | KS | Spearman `ρ` | Score | Status | Chart |
|--------|--------|------------|----------:|---------:|-------------:|------:|-----:|-------------:|------:|--------|-------|
| **AAPL** | Apple Inc. | 2026-09-26 | 885 | 0.947 | 0.983 | 0.0141 | 0.0336 | 0.920 | 19.2 | **NORMAL** | [SVG](examples/charts/aapl_10k_zipf.svg) |
| **MSFT** | MICROSOFT CORPORATION | 2026-06-30 | 1,374 | 0.940 | 0.974 | 0.0144 | 0.0558 | 0.983 | 22.1 | **NORMAL** | [SVG](examples/charts/msft_10k_zipf.svg) |
| **WMT** | Walmart Inc. | 2026-01-31 | 1,068 | 0.725 | 0.972 | 0.0220 | 0.0969 | 0.983 | 41.6 | **NORMAL** | [SVG](examples/charts/wmt_10k_zipf.svg) |
| **JPM** | JPMorgan Chase & Co | 2025-12-31 | 6,710 | 0.867 | 0.994 | 0.0104 | 0.0470 | 0.983 | 19.7 | **NORMAL** | [SVG](examples/charts/jpm_10k_zipf.svg) |
| **XOM** | Exxon Mobil Corporation | 2025-12-31 | 2,269 | 0.930 | 0.981 | 0.0125 | 0.0542 | 0.983 | 20.5 | **NORMAL** | [SVG](examples/charts/xom_10k_zipf.svg) |
| **JNJ** | Johnson & Johnson | 2025-12-28 | 2,586 | 0.930 | 0.991 | 0.0087 | 0.0391 | 0.983 | 15.1 | **NORMAL** | [SVG](examples/charts/jnj_10k_zipf.svg) |
| **SYNTH-UNIF** | Synthetic Uniform Random (Fraud Control) | N/A | 1,200 | 0.108 | 0.646 | 0.0706 | 0.3177 | 0.017 | 100.0 | **ALERT** | [SVG](examples/charts/synth-unif_zipf.svg) |
| **SYNTH-PAD** | Synthetic Threshold-Padded ($450k–$550k Control) | N/A | 1,200 | 3.186 | 0.774 | 0.1817 | 0.6339 | 0.183 | 100.0 | **ALERT** | [SVG](examples/charts/synth-pad_zipf.svg) |

### Example Charts

**Apple Inc. (10-K) — NORMAL (Score 19.2/100):**

![Apple 10-K Zipf Analysis](examples/charts/aapl_10k_zipf.svg)

**Synthetic Threshold-Padded Control — ALERT (Score 100.0/100):**

![Synthetic Fraud Control Zipf Analysis](examples/charts/synth-pad_zipf.svg)

## Running Tests & Reproducing the Benchmark

```bash
# Run the unit test suite
python3 -m unittest discover -s tests -v

# Re-run the live 6-company SEC 10-K benchmark
python3 examples/run_benchmark.py
```

## Disclaimer

Statistical deviation from Zipf's Law is a forensic screening signal, **not** proof of fraud. Legitimate business structures (such as regulated pricing, fixed contract sizes, or narrow-range disclosures) can cause elevated deviations, and conversely, conformity to Zipf's Law does not guarantee the absence of fraud.

## License

MIT
