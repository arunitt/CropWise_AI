"""Yield Prediction model — Train, compare, evaluate, and save one combined yield regression model.

Compares Linear/Ridge, Random Forest, Gradient Boosting, and HistGradientBoosting
supporting BOTH before_sowing and during_growth in ONE combined model.

Splits strictly by scenario_id (60/20/20) so paired records never cross splits.
Test set remains untouched until final evaluation.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline

PHASE3_ROOT = Path(__file__).resolve().parents[1]
if str(PHASE3_ROOT) not in sys.path:
    sys.path.insert(0, str(PHASE3_ROOT))

from config.feature_config import (
    ALL_FEATURES,
    CATEGORICAL_FEATURES,
    DATASET_PATH,
    EXCLUDED_FEATURES_AND_REASONS,
    FEATURE_GROUPS,
    GROUP_COL,
    MODELS_DIR,
    NUMERIC_FEATURES,
    REPORTS_DIR,
    STAGE_COL,
    TARGET_COL,
    load_dataset_rows,
)
from evaluation.svg_plots import (
    save_feature_importance_svg,
    save_model_comparison_svg,
    save_stage_comparison_svg,
)
from preprocessing.pipeline import (
    build_preprocessor,
    make_group_splits,
    to_object_array,
)

SEED = 42


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def reg_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
    y_pred = np.maximum(0.0, np.asarray(y_pred, dtype=float))
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(math.sqrt(mean_squared_error(y_true, y_pred)))
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) > 1 and np.var(y_true) > 0 else None
    return {
        "n": int(len(y_true)),
        "mean_actual": round(float(np.mean(y_true)), 4),
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4) if r2 is not None else None,
    }


def eval_by_stage(rows_subset: list[dict[str, str]], y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, dict[str, Any]]:
    stages = np.array([r[STAGE_COL] for r in rows_subset])
    out = {"overall": reg_metrics(y_true, y_pred)}
    for st in ("before_sowing", "during_growth"):
        mask = stages == st
        out[st] = reg_metrics(y_true[mask], y_pred[mask])
    return out


def build_models() -> dict[str, Pipeline]:
    # Log1p target transform handles wide multi-crop yield scales (cumin ~0.4 vs sugarcane ~60 t/ha)
    return {
        "ridge_regression_log1p": Pipeline([
            ("prep", build_preprocessor("linear")),
            ("reg", TransformedTargetRegressor(
                regressor=Ridge(alpha=3.0),
                func=np.log1p, inverse_func=np.expm1,
            )),
        ]),
        "random_forest_log1p": Pipeline([
            ("prep", build_preprocessor("tree_ohe")),
            ("reg", TransformedTargetRegressor(
                regressor=RandomForestRegressor(
                    n_estimators=180, max_depth=22, min_samples_leaf=3, max_features=0.35,
                    random_state=SEED, n_jobs=1,
                ),
                func=np.log1p, inverse_func=np.expm1,
            )),
        ]),
        "gradient_boosting_log1p": Pipeline([
            ("prep", build_preprocessor("tree_ohe")),
            ("reg", TransformedTargetRegressor(
                regressor=GradientBoostingRegressor(
                    n_estimators=200, learning_rate=0.06, max_depth=4,
                    subsample=0.85, min_samples_leaf=8, random_state=SEED,
                ),
                func=np.log1p, inverse_func=np.expm1,
            )),
        ]),
        "hist_gradient_boosting_log1p": Pipeline([
            ("prep", build_preprocessor("hgb")),
            ("reg", TransformedTargetRegressor(
                regressor=HistGradientBoostingRegressor(
                    max_iter=300, learning_rate=0.06, max_leaf_nodes=31,
                    min_samples_leaf=15, l2_regularization=1.0,
                    categorical_features=list(range(len(CATEGORICAL_FEATURES))),
                    random_state=SEED,
                ),
                func=np.log1p, inverse_func=np.expm1,
            )),
        ]),
    }


def eval_crop_wise(rows_subset: list[dict[str, str]], y_true: np.ndarray, y_pred: np.ndarray) -> list[dict[str, Any]]:
    buckets: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(rows_subset):
        buckets[r["crop_id"]].append(i)
    out = []
    for cid in sorted(buckets):
        idx = np.array(buckets[cid])
        m = reg_metrics(y_true[idx], y_pred[idx])
        # Relative MAE makes small-yield crops (cumin) comparable with sugarcane
        rel_mae = round(m["mae"] / m["mean_actual"] * 100.0, 2) if m["mean_actual"] > 0 else None
        out.append({
            "crop_id": cid,
            "n_test_rows": m["n"],
            "n_test_scenarios": m["n"] // 2,
            "mean_actual_t_ha": m["mean_actual"],
            "mae": m["mae"],
            "rmse": m["rmse"],
            "relative_mae_pct": rel_mae,
            "r2": m["r2"],
        })
    return out


def eval_missing_sensitivity(
    model: Pipeline,
    test_rows: list[dict[str, str]],
    y_test: np.ndarray,
    baseline_metrics: dict[str, Any],
) -> dict[str, Any]:
    out = {}
    for group_name, cols in FEATURE_GROUPS.items():
        masked = []
        for r in test_rows:
            copy = dict(r)
            for c in cols:
                copy[c] = ""
            masked.append(copy)
        pred = np.maximum(0.0, model.predict(to_object_array(masked)))
        m = reg_metrics(y_test, pred)
        out[group_name] = {
            **m,
            "delta_rmse": round(m["rmse"] - baseline_metrics["rmse"], 4),
            "delta_mae": round(m["mae"] - baseline_metrics["mae"], 4),
            "delta_r2": round((m["r2"] or 0.0) - (baseline_metrics["r2"] or 0.0), 4),
        }
    return out


def main() -> int:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    rows = load_dataset_rows(DATASET_PATH)
    y = np.array([float(r[TARGET_COL]) for r in rows], dtype=float)
    train_idx, val_idx, test_idx = make_group_splits(rows, seed=SEED)

    train_rows = [rows[i] for i in train_idx]
    val_rows = [rows[i] for i in val_idx]
    test_rows = [rows[i] for i in test_idx]
    X_train = to_object_array(train_rows)
    X_val = to_object_array(val_rows)
    X_test = to_object_array(test_rows)
    y_train, y_val, y_test = y[train_idx], y[val_idx], y[test_idx]

    # Simple baseline: crop_id training-set median yield
    crop_medians: dict[str, float] = {}
    by_crop_train: dict[str, list[float]] = defaultdict(list)
    for r, yt in zip(train_rows, y_train):
        by_crop_train[r["crop_id"]].append(float(yt))
    global_med = float(np.median(y_train))
    for cid, vals in by_crop_train.items():
        crop_medians[cid] = float(np.median(vals))
    base_val_pred = np.array([crop_medians.get(r["crop_id"], global_med) for r in val_rows])
    base_test_pred = np.array([crop_medians.get(r["crop_id"], global_med) for r in test_rows])

    # Train & compare candidate combined models (selection strictly on validation!)
    val_results: dict[str, dict[str, Any]] = {
        "crop_median_baseline": eval_by_stage(val_rows, y_val, base_val_pred),
    }
    fitted: dict[str, Pipeline] = {}
    for name, pipeline in build_models().items():
        print(f"Training {name}...", flush=True)
        pipeline.fit(X_train, y_train)
        fitted[name] = pipeline
        val_pred = np.maximum(0.0, pipeline.predict(X_val))
        val_results[name] = eval_by_stage(val_rows, y_val, val_pred)
        print(f"  val overall: {val_results[name]['overall']}", flush=True)

    candidate_names = [k for k in val_results if k != "crop_median_baseline"]
    best_name = min(
        candidate_names,
        key=lambda k: (val_results[k]["overall"]["rmse"], val_results[k]["overall"]["mae"], -val_results[k]["overall"]["r2"]),
    )
    best_model = fitted[best_name]

    # Untouched test evaluation (done once after selection)
    test_pred = np.maximum(0.0, best_model.predict(X_test))
    test_by_stage = eval_by_stage(test_rows, y_test, test_pred)
    base_test_by_stage = eval_by_stage(test_rows, y_test, base_test_pred)
    crop_metrics = eval_crop_wise(test_rows, y_test, test_pred)

    # Also compute log-space R² / RMSE for scale-fair multi-crop diagnostics
    log_rmse = round(float(math.sqrt(mean_squared_error(np.log1p(y_test), np.log1p(test_pred)))), 4)
    log_r2 = round(float(r2_score(np.log1p(y_test), np.log1p(test_pred))), 4)

    # Permutation feature importance on untouched test set (RMSE increase)
    print("Computing permutation feature importance...", flush=True)
    perm = permutation_importance(
        best_model, X_test, y_test,
        scoring="neg_root_mean_squared_error", n_repeats=4, random_state=SEED, n_jobs=1,
    )
    feat_imp = sorted(
        [
            (ALL_FEATURES[i], round(float(perm.importances_mean[i]), 5), round(float(perm.importances_std[i]), 5))
            for i in range(len(ALL_FEATURES))
        ],
        key=lambda x: -x[1],
    )
    with (REPORTS_DIR / "feature_importance.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["feature", "mean_rmse_increase_t_ha", "std_rmse_increase_t_ha"])
        w.writerows(feat_imp)

    # Missing-feature sensitivity analysis on test set
    missing_sensitivity = eval_missing_sensitivity(best_model, test_rows, y_test, test_by_stage["overall"])

    # Crop-wise CSV
    with (REPORTS_DIR / "crop_wise_metrics.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["crop_id", "n_test_rows", "n_test_scenarios", "mean_actual_t_ha", "mae", "rmse", "relative_mae_pct", "r2"])
        w.writeheader()
        w.writerows(crop_metrics)

    # Save model artifact, split IDs, and metadata
    model_path = MODELS_DIR / "best_yield_model.joblib"
    joblib.dump(best_model, model_path)

    split_groups = {
        "seed": SEED,
        "train_scenarios": sorted({rows[i][GROUP_COL] for i in train_idx}),
        "val_scenarios": sorted({rows[i][GROUP_COL] for i in val_idx}),
        "test_scenarios": sorted({rows[i][GROUP_COL] for i in test_idx}),
    }
    (MODELS_DIR / "split_scenarios.json").write_text(json.dumps(split_groups), encoding="utf-8")

    metadata = {
        "phase": "phase3_yield_prediction",
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "synthetic_only_disclaimer": "Synthetic experimental yield model trained on paired rule-based synthetic data. Predictions are NOT validated real-world agricultural yields.",
        "dataset_path": str(DATASET_PATH.relative_to(Path(__file__).resolve().parents[3])),
        "dataset_sha256": sha256_file(DATASET_PATH),
        "dataset_rows": len(rows),
        "split_strategy": "GroupShuffleSplit by scenario_id (60% train / 20% val / 20% untouched test). Zero paired-record overlap verified.",
        "split_sizes": {
            "train_rows": len(train_idx), "train_scenarios": len(split_groups["train_scenarios"]),
            "val_rows": len(val_idx), "val_scenarios": len(split_groups["val_scenarios"]),
            "test_rows": len(test_idx), "test_scenarios": len(split_groups["test_scenarios"]),
        },
        "target_col": TARGET_COL,
        "combined_model": True,
        "supported_stages": ["before_sowing", "during_growth"],
        "features": {
            "categorical": CATEGORICAL_FEATURES,
            "numeric": NUMERIC_FEATURES,
            "total_count": len(ALL_FEATURES),
        },
        "excluded_features": EXCLUDED_FEATURES_AND_REASONS,
        "best_model_name": best_name,
        "selection_rule": "Lowest overall validation RMSE (tie-break: MAE, then -R2)",
        "test_metrics_by_stage": test_by_stage,
        "test_log1p_metrics": {"log_rmse": log_rmse, "log_r2": log_r2},
        "baseline_test_metrics_by_stage": base_test_by_stage,
        "random_seed": SEED,
    }
    (MODELS_DIR / "model_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # Reports JSON & SVG plots
    (REPORTS_DIR / "model_comparison.json").write_text(json.dumps({
        "best_model": best_name,
        "validation_results": val_results,
    }, indent=2), encoding="utf-8")

    (REPORTS_DIR / "test_evaluation.json").write_text(json.dumps({
        "best_model": best_name,
        "test_metrics_by_stage": test_by_stage,
        "test_log1p_metrics": {"log_rmse": log_rmse, "log_r2": log_r2},
        "baseline_test_metrics_by_stage": base_test_by_stage,
        "weakest_5_crops_by_rel_mae": sorted(crop_metrics, key=lambda x: -(x["relative_mae_pct"] or 0))[:5],
        "strongest_5_crops_by_rel_mae": sorted(crop_metrics, key=lambda x: (x["relative_mae_pct"] or 999))[:5],
    }, indent=2), encoding="utf-8")

    (REPORTS_DIR / "missing_feature_analysis.json").write_text(json.dumps({
        "baseline_test_overall": test_by_stage["overall"],
        "masked_group_results": missing_sensitivity,
    }, indent=2), encoding="utf-8")

    save_model_comparison_svg(REPORTS_DIR / "model_comparison.svg", val_results)
    save_stage_comparison_svg(REPORTS_DIR / "stage_comparison.svg", test_by_stage)
    save_feature_importance_svg(REPORTS_DIR / "feature_importance.svg", feat_imp)

    print(json.dumps({
        "best_model": best_name,
        "val_overall": {k: v["overall"] for k, v in val_results.items()},
        "test_by_stage": test_by_stage,
        "test_log1p_metrics": {"log_rmse": log_rmse, "log_r2": log_r2},
        "baseline_test_overall": base_test_by_stage["overall"],
        "top_10_features": feat_imp[:10],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
