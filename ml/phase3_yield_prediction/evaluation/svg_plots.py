"""Zero-dependency SVG chart generators for Yield Prediction evaluation reports."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any


def _svg_wrap(width: int, height: int, title: str, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{escape(title)}" '
        f'style="font-family:Segoe UI,Arial,sans-serif;background:#ffffff">\n'
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>\n'
        f'{body}\n</svg>\n'
    )


def save_model_comparison_svg(
    out_path: Path,
    val_results: dict[str, dict[str, Any]],
    title: str = "Yield Prediction Model — Combined Yield Regression — Validation Comparison",
) -> None:
    models = list(val_results.keys())
    w, h = 800, 410
    pad_l, pad_r, pad_t, pad_b = 70, 36, 58, 92
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
    group_w = pw / max(1, len(models))

    max_rmse = max(float(v["overall"]["rmse"]) for v in val_results.values()) or 1.0
    max_mae = max(float(v["overall"]["mae"]) for v in val_results.values()) or 1.0
    scale_err = max(max_rmse, max_mae) * 1.15
    bar_w = min(40, group_w / 3.4)

    parts = [
        f'<text x="{pad_l}" y="28" font-size="16" font-weight="700" fill="#0f172a">{escape(title)}</text>',
        f'<text x="{pad_l}" y="46" font-size="11" fill="#475569">Synthetic validation set (lower MAE/RMSE is better; R² shown under label)</text>',
    ]
    for i in range(6):
        frac = i / 5
        y = pad_t + (1 - frac) * ph
        val = frac * scale_err
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l+pw}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l-8}" y="{y+4:.1f}" font-size="11" fill="#475569" text-anchor="end">{val:.2f}</text>')

    parts.append(f'<text x="18" y="{pad_t+ph/2}" font-size="12" fill="#1e293b" text-anchor="middle" transform="rotate(-90 18 {pad_t+ph/2})">Error (tonnes / hectare)</text>')

    for idx, model in enumerate(models):
        gx = pad_l + idx * group_w + group_w / 2
        m = val_results[model]["overall"]
        rmse_v = float(m["rmse"])
        mae_v = float(m["mae"])
        r2_v = float(m["r2"])

        bx1 = gx - bar_w - 4
        bh1 = (rmse_v / scale_err) * ph
        by1 = pad_t + ph - bh1
        parts.append(f'<rect x="{bx1:.1f}" y="{by1:.1f}" width="{bar_w:.1f}" height="{bh1:.1f}" rx="3" fill="#2563eb"/>')
        parts.append(f'<text x="{bx1+bar_w/2:.1f}" y="{by1-5:.1f}" font-size="10" fill="#0f172a" text-anchor="middle">{rmse_v:.2f}</text>')

        bx2 = gx + 4
        bh2 = (mae_v / scale_err) * ph
        by2 = pad_t + ph - bh2
        parts.append(f'<rect x="{bx2:.1f}" y="{by2:.1f}" width="{bar_w:.1f}" height="{bh2:.1f}" rx="3" fill="#15803d"/>')
        parts.append(f'<text x="{bx2+bar_w/2:.1f}" y="{by2-5:.1f}" font-size="10" fill="#0f172a" text-anchor="middle">{mae_v:.2f}</text>')

        parts.append(f'<text x="{gx:.1f}" y="{pad_t+ph+20}" font-size="11" font-weight="600" fill="#1e293b" text-anchor="middle">{escape(model)}</text>')
        parts.append(f'<text x="{gx:.1f}" y="{pad_t+ph+36}" font-size="10.5" fill="#475569" text-anchor="middle">R² = {r2_v:.4f}</text>')

    parts.append(f'<rect x="{pad_l}" y="{h-26}" width="12" height="12" rx="2" fill="#2563eb"/>')
    parts.append(f'<text x="{pad_l+17}" y="{h-16}" font-size="11" fill="#334155">RMSE (t/ha)</text>')
    parts.append(f'<rect x="{pad_l+130}" y="{h-26}" width="12" height="12" rx="2" fill="#15803d"/>')
    parts.append(f'<text x="{pad_l+147}" y="{h-16}" font-size="11" fill="#334155">MAE (t/ha)</text>')

    out_path.write_text(_svg_wrap(w, h, title, "\n".join(parts)), encoding="utf-8")


def save_stage_comparison_svg(
    out_path: Path,
    test_summary: dict[str, dict[str, Any]],
    title: str = "Test Performance by Prediction Stage (Synthetic Dataset)",
) -> None:
    stages = ["overall", "before_sowing", "during_growth"]
    labels = ["Overall (n=2000)", "Before Sowing (n=1000)", "During Growth (n=1000)"]
    colors = ["#475569", "#d97706", "#15803d"]
    w, h = 760, 380
    pad_l, pad_r, pad_t, pad_b = 70, 36, 56, 72
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
    group_w = pw / len(stages)
    max_err = max(max(float(test_summary[s]["rmse"]), float(test_summary[s]["mae"])) for s in stages) * 1.18 or 1.0
    bar_w = 48

    parts = [
        f'<text x="{pad_l}" y="28" font-size="16" font-weight="700" fill="#0f172a">{escape(title)}</text>',
        f'<text x="{pad_l}" y="46" font-size="11" fill="#475569">Single combined regression model evaluated on untouched test scenarios</text>',
    ]
    for i in range(6):
        frac = i / 5
        y = pad_t + (1 - frac) * ph
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l+pw}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l-8}" y="{y+4:.1f}" font-size="11" fill="#475569" text-anchor="end">{frac*max_err:.2f}</text>')

    for idx, (stage, lbl, col) in enumerate(zip(stages, labels, colors)):
        gx = pad_l + idx * group_w + group_w / 2
        m = test_summary[stage]
        for b_idx, (metric, m_col) in enumerate([("rmse", col), ("mae", "#94a3b8")]):
            val = float(m[metric])
            bh = (val / max_err) * ph
            bx = gx - bar_w - 4 if b_idx == 0 else gx + 4
            by = pad_t + ph - bh
            parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="3" fill="{m_col}"/>')
            parts.append(f'<text x="{bx+bar_w/2:.1f}" y="{by-5:.1f}" font-size="10" fill="#0f172a" text-anchor="middle">{metric.upper()} {val:.2f}</text>')
        parts.append(f'<text x="{gx:.1f}" y="{pad_t+ph+22}" font-size="11.5" font-weight="600" fill="#1e293b" text-anchor="middle">{escape(lbl)}</text>')
        parts.append(f'<text x="{gx:.1f}" y="{pad_t+ph+38}" font-size="10.5" fill="#475569" text-anchor="middle">R² = {float(m["r2"]):.4f}</text>')

    out_path.write_text(_svg_wrap(w, h, title, "\n".join(parts)), encoding="utf-8")


def save_feature_importance_svg(
    out_path: Path,
    items: list[tuple[str, float, float]],
    title: str = "Top 20 Permutation Feature Importances (Test RMSE Increase)",
) -> None:
    top = items[:20]
    w, h = 780, max(320, 90 + len(top) * 24)
    pad_l, pad_r, pad_t = 250, 72, 56
    pw = w - pad_l - pad_r
    max_val = max((v for _, v, _ in top), default=0.01) or 0.01

    parts = [
        f'<text x="24" y="28" font-size="16" font-weight="700" fill="#0f172a">{escape(title)}</text>',
        f'<text x="24" y="46" font-size="11" fill="#475569">Mean increase in test RMSE (t/ha) when feature is shuffled — synthetic relationships only</text>',
    ]
    for i, (name, mean, std) in enumerate(top):
        y = pad_t + i * 24
        bar_len = max(0.0, mean) / max_val * pw
        parts.append(f'<text x="{pad_l-10}" y="{y+14}" font-size="11" fill="#1e293b" text-anchor="end">{escape(name)}</text>')
        parts.append(f'<rect x="{pad_l}" y="{y+3}" width="{bar_len:.1f}" height="15" rx="3" fill="#15803d"/>')
        ex1 = max(pad_l, pad_l + (mean - std) / max_val * pw)
        ex2 = min(pad_l + pw, pad_l + (mean + std) / max_val * pw)
        parts.append(f'<line x1="{ex1:.1f}" y1="{y+10.5}" x2="{ex2:.1f}" y2="{y+10.5}" stroke="#0f172a" stroke-width="1.2"/>')
        parts.append(f'<text x="{pad_l+bar_len+6:.1f}" y="{y+14}" font-size="10" fill="#334155">+{mean:.4f}</text>')

    out_path.write_text(_svg_wrap(w, h, title, "\n".join(parts)), encoding="utf-8")
