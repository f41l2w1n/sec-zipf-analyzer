"""Pure-Python SVG chart generator for Zipf's Law distributions."""

from __future__ import annotations

import html
import math
from pathlib import Path

from .parser import FilingData
from .zipf import AlertLevel, ZipfReport


def render_zipf_svg(report: ZipfReport, filing: FilingData | None = None) -> str:
    """Render a publication-quality dual-panel SVG comparing empirical vs Zipf's Law.

    Left panel:  Leading-digit distribution (Observed bars vs Theoretical Zipf s=1 markers)
    Right panel: Log-log rank-frequency plot (Observed points vs Ideal Zipf s=1 slope)
    """
    width, height = 960, 440
    bg = "#0f172a"
    panel_bg = "#1e293b"
    text_main = "#f8fafc"
    text_muted = "#94a3b8"
    grid_color = "#334155"
    bar_normal = "#38bdf8"
    bar_flagged = "#f43f5e"
    zipf_line = "#fbbf24"
    fit_line = "#34d399"

    badge_colors = {
        AlertLevel.NORMAL: ("#065f46", "#34d399"),
        AlertLevel.WARNING: ("#78350f", "#fbbf24"),
        AlertLevel.ALERT: ("#7f1d1d", "#f87171"),
    }
    badge_bg, badge_fg = badge_colors[report.alert_level]

    title = (
        f"{filing.entity_name} ({filing.form_type or 'Filing'} {filing.period_end_date})"
        if filing
        else "SEC Filing Zipf's Law Analysis"
    )
    subtitle = (
        f"N={report.sample_size:,} facts | s={report.zipf_exponent:.3f} (ideal 1.000) | "
        f"R²={report.r_squared:.3f} | MAD={report.mad:.4f} | KS={report.ks_statistic:.4f} | "
        f"Anomaly Score={report.anomaly_score:.1f}/100"
    )

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="system-ui, -apple-system, Segoe UI, Roboto, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="{bg}" rx="12"/>',
        # Header
        f'<text x="28" y="36" fill="{text_main}" font-size="18" font-weight="700">{html.escape(title)}</text>',
        f'<text x="28" y="56" fill="{text_muted}" font-size="12">{html.escape(subtitle)}</text>',
        # Alert badge
        f'<rect x="{width - 148}" y="20" width="120" height="30" rx="15" fill="{badge_bg}" stroke="{badge_fg}" stroke-width="1.5"/>',
        f'<text x="{width - 88}" y="40" fill="{badge_fg}" font-size="13" font-weight="700" text-anchor="middle">{report.alert_level.value}</text>',
    ]

    # --- Left Panel: Digit Distribution Bar Chart ---
    lx, ly, lw, lh = 28, 76, 444, 336
    parts.append(f'<rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" rx="8" fill="{panel_bg}"/>')
    parts.append(f'<text x="{lx + 16}" y="{ly + 24}" fill="{text_main}" font-size="13" font-weight="600">Leading-Digit Distribution vs Zipf\'s Law (s = 1)</text>')

    px0, py0, pw, ph = lx + 46, ly + 42, lw - 66, lh - 92
    max_pct = max(
        40.0,
        max((max(d.observed_pct, d.expected_zipf_pct) for d in report.digit_stats), default=40.0) * 1.12,
    )
    max_pct = math.ceil(max_pct / 5.0) * 5.0

    # Gridlines
    for i in range(5):
        val = max_pct * i / 4.0
        gy = py0 + ph - (val / max_pct) * ph
        parts.append(f'<line x1="{px0}" y1="{gy:.1f}" x2="{px0 + pw}" y2="{gy:.1f}" stroke="{grid_color}" stroke-dasharray="3,3"/>')
        parts.append(f'<text x="{px0 - 8}" y="{gy + 4:.1f}" fill="{text_muted}" font-size="10" text-anchor="end">{val:.0f}%</text>')

    bar_slot = pw / 9.0
    bar_w = bar_slot * 0.56
    zipf_pts: list[str] = []

    for idx, ds in enumerate(report.digit_stats):
        cx = px0 + bar_slot * (idx + 0.5)
        bh = (ds.observed_pct / max_pct) * ph
        bx = cx - bar_w / 2.0
        by = py0 + ph - bh
        color = bar_flagged if ds.flagged else bar_normal
        parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" fill="{color}" rx="3" opacity="0.9"/>')
        parts.append(f'<text x="{cx:.1f}" y="{by - 4:.1f}" fill="{text_main}" font-size="9" text-anchor="middle">{ds.observed_pct:.1f}%</text>')
        parts.append(f'<text x="{cx:.1f}" y="{py0 + ph + 16}" fill="{text_main}" font-size="11" font-weight="600" text-anchor="middle">{ds.digit}</text>')

        zy = py0 + ph - (ds.expected_zipf_pct / max_pct) * ph
        zipf_pts.append(f"{cx:.1f},{zy:.1f}")

    parts.append(f'<polyline points="{" ".join(zipf_pts)}" fill="none" stroke="{zipf_line}" stroke-width="2.5"/>')
    for pt in zipf_pts:
        x_s, y_s = pt.split(",")
        parts.append(f'<circle cx="{x_s}" cy="{y_s}" r="4" fill="{zipf_line}" stroke="{panel_bg}" stroke-width="1.5"/>')

    # Legend left
    ly_leg = ly + lh - 16
    parts.append(f'<rect x="{px0}" y="{ly_leg - 9}" width="10" height="10" rx="2" fill="{bar_normal}"/>')
    parts.append(f'<text x="{px0 + 15}" y="{ly_leg}" fill="{text_muted}" font-size="10">Observed</text>')
    parts.append(f'<rect x="{px0 + 82}" y="{ly_leg - 9}" width="10" height="10" rx="2" fill="{bar_flagged}"/>')
    parts.append(f'<text x="{px0 + 97}" y="{ly_leg}" fill="{text_muted}" font-size="10">Flagged (|z|≥3)</text>')
    parts.append(f'<line x1="{px0 + 190}" y1="{ly_leg - 4}" x2="{px0 + 206}" y2="{ly_leg - 4}" stroke="{zipf_line}" stroke-width="2.5"/>')
    parts.append(f'<text x="{px0 + 212}" y="{ly_leg}" fill="{text_muted}" font-size="10">Zipf\'s Law (1/d)</text>')

    # --- Right Panel: Log-Log Rank-Frequency Plot ---
    rx, ry, rw, rh = 488, 76, 444, 336
    parts.append(f'<rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="8" fill="{panel_bg}"/>')
    parts.append(f'<text x="{rx + 16}" y="{ry + 24}" fill="{text_main}" font-size="13" font-weight="600">Log-Log Rank-Frequency Plot (Slope = -s)</text>')

    qx0, qy0, qw, qh = rx + 54, ry + 42, rw - 74, rh - 92
    counts_desc = sorted([d.count for d in report.digit_stats], reverse=True)
    pos_pts = [(math.log10(r), math.log10(c)) for r, c in enumerate(counts_desc, 1) if c > 0]

    if pos_pts:
        x_min, x_max = 0.0, math.log10(9.5)
        y_vals = [y for _, y in pos_pts]
        # Also include ideal Zipf line endpoints anchored at rank 1
        y_top = max(y_vals) + 0.15
        y_bot = min(min(y_vals), y_vals[0] - math.log10(9.0)) - 0.15
        if y_top <= y_bot:
            y_top = y_bot + 1.0

        def map_x(lx_val: float) -> float:
            return qx0 + ((lx_val - x_min) / (x_max - x_min)) * qw

        def map_y(ly_val: float) -> float:
            return qy0 + qh - ((ly_val - y_bot) / (y_top - y_bot)) * qh

        # Grid
        for r_tick in (1, 2, 3, 5, 9):
            gx = map_x(math.log10(r_tick))
            parts.append(f'<line x1="{gx:.1f}" y1="{qy0}" x2="{gx:.1f}" y2="{qy0 + qh}" stroke="{grid_color}" stroke-dasharray="3,3"/>')
            parts.append(f'<text x="{gx:.1f}" y="{qy0 + qh + 16}" fill="{text_muted}" font-size="10" text-anchor="middle">r={r_tick}</text>')

        for i in range(5):
            yv = y_bot + (y_top - y_bot) * i / 4.0
            gy = map_y(yv)
            parts.append(f'<line x1="{qx0}" y1="{gy:.1f}" x2="{qx0 + qw}" y2="{gy:.1f}" stroke="{grid_color}" stroke-dasharray="3,3"/>')
            parts.append(f'<text x="{qx0 - 8}" y="{gy + 4:.1f}" fill="{text_muted}" font-size="10" text-anchor="end">{10**yv:.0f}</text>')

        # Ideal Zipf (s = 1) reference line anchored at total * q(1)
        expected_r1 = report.digit_stats[0].expected_count
        if expected_r1 > 0:
            iy0 = math.log10(expected_r1)
            iy1 = iy0 - math.log10(9.0)
            parts.append(
                f'<line x1="{map_x(0.0):.1f}" y1="{map_y(iy0):.1f}" '
                f'x2="{map_x(math.log10(9.0)):.1f}" y2="{map_y(iy1):.1f}" '
                f'stroke="{zipf_line}" stroke-width="2" stroke-dasharray="6,4"/>'
            )

        # Fitted OLS line
        mx = sum(x for x, _ in pos_pts) / len(pos_pts)
        my = sum(y for _, y in pos_pts) / len(pos_pts)
        intercept = my + report.zipf_exponent * mx
        fy0 = intercept
        fy1 = intercept - report.zipf_exponent * math.log10(9.0)
        parts.append(
            f'<line x1="{map_x(0.0):.1f}" y1="{map_y(fy0):.1f}" '
            f'x2="{map_x(math.log10(9.0)):.1f}" y2="{map_y(fy1):.1f}" '
            f'stroke="{fit_line}" stroke-width="2"/>'
        )

        # Data points
        for lx_v, ly_v in pos_pts:
            parts.append(
                f'<circle cx="{map_x(lx_v):.1f}" cy="{map_y(ly_v):.1f}" r="4.5" '
                f'fill="{bar_normal}" stroke="{text_main}" stroke-width="1.2"/>'
            )

    # Legend right
    ry_leg = ry + rh - 16
    parts.append(f'<line x1="{qx0}" y1="{ry_leg - 4}" x2="{qx0 + 18}" y2="{ry_leg - 4}" stroke="{zipf_line}" stroke-width="2" stroke-dasharray="5,3"/>')
    parts.append(f'<text x="{qx0 + 24}" y="{ry_leg}" fill="{text_muted}" font-size="10">Ideal Zipf (s=1.00)</text>')
    parts.append(f'<line x1="{qx0 + 148}" y1="{ry_leg - 4}" x2="{qx0 + 166}" y2="{ry_leg - 4}" stroke="{fit_line}" stroke-width="2"/>')
    parts.append(f'<text x="{qx0 + 172}" y="{ry_leg}" fill="{text_muted}" font-size="10">OLS Fit (s={report.zipf_exponent:.2f}, R²={report.r_squared:.2f})</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def save_zipf_svg(report: ZipfReport, output_path: str | Path, filing: FilingData | None = None) -> Path:
    """Write the SVG chart to disk and return the saved path."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_zipf_svg(report, filing), encoding="utf-8")
    return path
