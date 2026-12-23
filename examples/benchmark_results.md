# SEC 10-K Zipf's Law Benchmark Results

Generated deterministically by `examples/run_benchmark.py` (zero AI).

## Summary Table

| Ticker | Entity | Period End | Facts (N) | Zipf `s` | Log-Log `R²` | MAD | KS | Spearman `ρ` | Score | Status | Chart |
|--------|--------|------------|----------:|---------:|-------------:|------:|-----:|-------------:|------:|--------|-------|
| **AAPL** | Apple Inc. | 2026-09-26 | 885 | 0.947 | 0.983 | 0.0141 | 0.0336 | 0.920 | 19.2 | **NORMAL** | [SVG](charts/aapl_10k_zipf.svg) |
| **MSFT** | MICROSOFT CORPORATION | 2026-06-30 | 1,374 | 0.940 | 0.974 | 0.0144 | 0.0558 | 0.983 | 22.1 | **NORMAL** | [SVG](charts/msft_10k_zipf.svg) |
| **WMT** | Walmart Inc. | 2026-01-31 | 1,068 | 0.725 | 0.972 | 0.0220 | 0.0969 | 0.983 | 41.6 | **NORMAL** | [SVG](charts/wmt_10k_zipf.svg) |
| **JPM** | JPMorgan Chase & Co | 2025-12-31 | 6,710 | 0.867 | 0.994 | 0.0104 | 0.0470 | 0.983 | 19.7 | **NORMAL** | [SVG](charts/jpm_10k_zipf.svg) |
| **XOM** | Exxon Mobil Corporation | 2025-12-31 | 2,269 | 0.930 | 0.981 | 0.0125 | 0.0542 | 0.983 | 20.5 | **NORMAL** | [SVG](charts/xom_10k_zipf.svg) |
| **JNJ** | Johnson & Johnson | 2025-12-28 | 2,586 | 0.930 | 0.991 | 0.0087 | 0.0391 | 0.983 | 15.1 | **NORMAL** | [SVG](charts/jnj_10k_zipf.svg) |
| **SYNTH-UNIF** | Synthetic Uniform Random (Fraud Control) | N/A | 1,200 | 0.108 | 0.646 | 0.0706 | 0.3177 | 0.017 | 100.0 | **ALERT** | [SVG](charts/synth-unif_zipf.svg) |
| **SYNTH-PAD** | Synthetic Threshold-Padded ($450k-$550k Control) | N/A | 1,200 | 3.186 | 0.774 | 0.1817 | 0.6339 | 0.183 | 100.0 | **ALERT** | [SVG](charts/synth-pad_zipf.svg) |

## SEC Filing URLs Tested

- **AAPL** (Apple Inc.): `https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926_htm.xml`
- **MSFT** (Microsoft Corp.): `https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630_htm.xml`
- **WMT** (Walmart Inc.): `https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/wmt-20260131_htm.xml`
- **JPM** (JPMorgan Chase & Co.): `https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231_htm.xml`
- **XOM** (Exxon Mobil Corp.): `https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/xom-20251231_htm.xml`
- **JNJ** (Johnson & Johnson): `https://www.sec.gov/Archives/edgar/data/200406/000020040626000016/jnj-20251228_htm.xml`
