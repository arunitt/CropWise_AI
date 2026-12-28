"""Zero-dependency SVG chart generators for Crop Success evaluation plots."""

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


def save_reliability_curves_svg(
    out_path: Path,
    curves: dict[str, list[dict[str, Any]]],
    metrics: dict[str, dict[str, float]],
    title: str = "Reliability Curves (Untouched Test Set)",
) -> None:
    w, h = 760, 480
    pad_l, pad_r, pad_t, pad_b = 70, 210, 56, 62
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
    colors = {
        "uncalibrated": "#64748b",
        "sigmoid": "#15803d",
        "isotonic": "#2563eb",
    }

    parts = [
        f'<text x="{pad_l}" y="28" font-size="17" font-weight="700" fill="#0f172a">{escape(title)}</text>',
        f'<text x="{pad_l}" y="46" font-size="11.5" fill="#475569">Synthetic evaluation only — calibrated probabilities do not guarantee real-world farm outcomes</text>',
    ]
    # Grid lines
    for i in range(6):
        v = i / 5
        x = pad_l + v * pw
        y = pad_t + (1 - v) * ph
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l+pw}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<line x1="{x:.1f}" y1="{pad_t}" x2="{x:.1f}" y2="{pad_t+ph}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l-10}" y="{y+4:.1f}" font-size="11" fill="#475569" text-anchor="end">{v:.1f}</text>')
        parts.append(f'<text x="{x:.1f}" y="{pad_t+ph+20}" font-size="11" fill="#475569" text-anchor="middle">{v:.1f}</text>')

    # Axes & diagonal
    parts.append(f'<rect x="{pad_l}" y="{pad_t}" width="{pw}" height="{ph}" fill="none" stroke="#94a3b8" stroke-width="1.2"/>')
    parts.append(f'<line x1="{pad_l}" y1="{pad_t+ph}" x2="{pad_l+pw}" y2="{pad_t}" stroke="#94a3b8" stroke-dasharray="5,5" stroke-width="1.5"/>')
    parts.append(f'<text x="{pad_l+pw/2}" y="{h-18}" font-size="12" fill="#1e293b" text-anchor="middle">Mean predicted probability</text>')
    parts.append(f'<text x="20" y="{pad_t+ph/2}" font-size="12" fill="#1e293b" text-anchor="middle" transform="rotate(-90 20 {pad_t+ph/2})">Observed fraction of productive harvests</text>')

    # Curves
    leg_y = pad_t + 26
    parts.append(f'<line x1="{pad_l+pw+20}" y1="{leg_y-4}" x2="{pad_l+pw+46}" y2="{leg_y-4}" stroke="#94a3b8" stroke-dasharray="5,5" stroke-width="1.6"/>')
    parts.append(f'<text x="{pad_l+pw+52}" y="{leg_y}" font-size="11.5" fill="#334155">Perfect calibration</text>')
    leg_y += 28

    for name, bins in curves.items():
        col = colors.get(name, "#0f172a")
        pts = []
        for b in bins:
            if b["count"] == 0:
                continue
            x = pad_l + b["mean_pred"] * pw
            y = pad_t + (1 - b["frac_pos"]) * ph
            pts.append(f"{x:.1f},{y:.1f}")
        if pts:
            parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{col}" stroke-width="2.4"/>')
            for pt in pts:
                px, py = pt.split(",")
                parts.append(f'<circle cx="{px}" cy="{py}" r="4" fill="{col}" stroke="#ffffff" stroke-width="1.2"/>')
        m = metrics.get(name, {})
        parts.append(f'<line x1="{pad_l+pw+20}" y1="{leg_y-4}" x2="{pad_l+pw+46}" y2="{leg_y-4}" stroke="{col}" stroke-width="2.6"/>')
        parts.append(f'<circle cx="{pad_l+pw+33}" cy="{leg_y-4}" r="3.5" fill="{col}"/>')
        parts.append(f'<text x="{pad_l+pw+52}" y="{leg_y}" font-size="11.5" font-weight="600" fill="#0f172a">{escape(name)}</text>')
        parts.append(f'<text x="{pad_l+pw+52}" y="{leg_y+14}" font-size="10.5" fill="#475569">Brier: {m.get("brier_score", 0):.4f} · ECE: {m.get("ece", 0):.4f}</text>')
        parts.append(f'<text x="{pad_l+pw+52}" y="{leg_y+27}" font-size="10.5" fill="#475569">Log loss: {m.get("log_loss", 0):.4f}</text>')
        leg_y += 50

    out_path.write_text(_svg_wrap(w, h, title, "\n".join(parts)), encoding="utf-8")


def save_model_comparison_svg(
    out_path: Path,
    results: dict[str, dict[str, float]],
    title: str = "Validation Model Comparison (Synthetic Dataset)",
) -> None:
    models = list(results.keys())
    metrics = [("roc_auc", "ROC-AUC", "#15803d"), ("f1", "F1-Score", "#2563eb"), ("accuracy", "Accuracy", "#0f766e")]
    w, h = 760, 400
    pad_l, pad_r, pad_t, pad_b = 64, 30, 56, 72
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
    group_w = pw / max(1, len(models))
    bar_w = min(38, group_w / (len(metrics) + 1.1))

    parts = [
        f'<text x="{pad_l}" y="28" font-size="17" font-weight="700" fill="#0f172a">{escape(title)}</text>',
        f'<text x="{pad_l}" y="46" font-size="11.5" fill="#475569">Higher is better (0.0 to 1.0) · Raw validation metrics before calibration</text>',
    ]
    for i in range(6):
        v = i / 5
        y = pad_t + (1 - v) * ph
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l+pw}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l-8}" y="{y+4:.1f}" font-size="11" fill="#475569" text-anchor="end">{v:.1f}</text>')

    for idx, model in enumerate(models):
        gx = pad_l + idx * group_w + group_w / 2
        start_x = gx - (len(metrics) * bar_w + (len(metrics) - 1) * 6) / 2
        for m_idx, (key, _label, col) in enumerate(metrics):
            val = float(results[model][key])
            bh = val * ph
            bx = start_x + m_idx * (bar_w + 6)
            by = pad_t + ph - bh
            parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="3" fill="{col}"/>')
            parts.append(f'<text x="{bx+bar_w/2:.1f}" y="{by-5:.1f}" font-size="9.5" fill="#0f172a" text-anchor="middle">{val:.3f}</text>')
        parts.append(f'<text x="{gx:.1f}" y="{pad_t+ph+20}" font-size="11.5" font-weight="600" fill="#1e293b" text-anchor="middle">{escape(model)}</text>')
        brier = results[model]["brier_score"]
        ll = results[model]["log_loss"]
        parts.append(f'<text x="{gx:.1f}" y="{pad_t+ph+35}" font-size="10" fill="#475569" text-anchor="middle">Brier {brier:.4f} · LogLoss {ll:.4f}</text>')

    # Legend
    lx = pad_l
    for _key, label, col in metrics:
        parts.append(f'<rect x="{lx}" y="{h-24}" width="12" height="12" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx+17}" y="{h-14}" font-size="11" fill="#334155">{escape(label)}</text>')
        lx += 110

    out_path.write_text(_svg_wrap(w, h, title, "\n".join(parts)), encoding="utf-8")


def save_feature_importance_svg(
    out_path: Path,
    items: list[tuple[str, float, float]],
    title: str = "Top 20 Permutation Feature Importances (Test ROC-AUC Drop)",
) -> None:
    top = items[:20]
    w, h = 760, max(320, 90 + len(top) * 24)
    pad_l, pad_r, pad_t, pad_b = 240, 64, 56, 36
    pw = w - pad_l - pad_r
    max_val = max((v for _, v, _ in top), default=0.01) or 0.01

    parts = [
        f'<text x="24" y="28" font-size="16" font-weight="700" fill="#0f172a">{escape(title)}</text>',
        f'<text x="24" y="46" font-size="11" fill="#475569">Mean drop in untouched test ROC-AUC when feature is randomly permuted (error bars: ±1 SD)</text>',
    ]
    for i, (name, mean, std) in enumerate(top):
        y = pad_t + i * 24
        bar_len = max(0.0, mean) / max_val * pw
        parts.append(f'<text x="{pad_l-10}" y="{y+14}" font-size="11" fill="#1e293b" text-anchor="end">{escape(name)}</text>')
        parts.append(f'<rect x="{pad_l}" y="{y+3}" width="{bar_len:.1f}" height="15" rx="3" fill="#15803d"/>')
        ex1 = max(pad_l, pad_l + (mean - std) / max_val * pw)
        ex2 = min(pad_l + pw, pad_l + (mean + std) / max_val * pw)
        parts.append(f'<line x1="{ex1:.1f}" y1="{y+10.5}" x2="{ex2:.1f}" y2="{y+10.5}" stroke="#0f172a" stroke-width="1.2"/>')
        parts.append(f'<text x="{pad_l+bar_len+6:.1f}" y="{y+14}" font-size="10" fill="#334155">{mean:.4f}</text>')

    out_path.write_text(_svg_wrap(w, h, title, "\n".join(parts)), encoding="utf-8")
