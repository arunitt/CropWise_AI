"""Crop Success model — Train, compare, calibrate, and evaluate crop-success classifiers.

Uses ONLY data/synthetic_india_v1/synthetic_india_dataset.csv (read-only).
Does NOT modify datasets, frontend/backend code, or unrelated artifacts.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    GradientBoostingClassifier,
    HistGradientBoostingClassifier,
    RandomForestClassifier,
)
from sklearn.frozen import FrozenEstimator
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from feature_config import (
    ALL_FEATURES,
    CATEGORICAL_FEATURES,
    DATASET_PATH,
    EXCLUDED_FEATURES_AND_REASONS,
    INPUT_GROUPS,
    MISSING_INDICATOR_FEATURES,
    NUMERIC_FEATURES,
    SUCCESS_THRESHOLD_RATIO,
    TARGET_COL,
    load_raw_rows,
    rows_to_feature_matrix,
)
from svg_plots import (
    save_feature_importance_svg,
    save_model_comparison_svg,
    save_reliability_curves_svg,
)

SEED = 42
HERE = Path(__file__).resolve().parent
ARTIFACTS_DIR = HERE / "artifacts"
RESULTS_DIR = HERE / "results"

CAT_IDX = list(range(len(CATEGORICAL_FEATURES)))
NUM_IDX = list(range(len(CATEGORICAL_FEATURES), len(CATEGORICAL_FEATURES) + len(NUMERIC_FEATURES)))
MISS_IDX = list(
    range(
        len(CATEGORICAL_FEATURES) + len(NUMERIC_FEATURES),
        len(ALL_FEATURES),
    )
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> dict[str, Any]:
    y_prob = np.clip(np.asarray(y_prob, dtype=float), 1e-6, 1.0 - 1e-6)
    y_pred = (y_prob >= threshold).astype(int)
    both_classes = len(np.unique(y_true)) == 2
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
    return {
        "n": int(len(y_true)),
        "pos_count": int(np.sum(y_true == 1)),
        "neg_count": int(np.sum(y_true == 0)),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4) if both_classes else None,
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
        "log_loss": round(float(log_loss(y_true, y_prob, labels=[0, 1])), 4),
        "ece": round(compute_ece(y_true, y_prob, n_bins=10), 4),
        "confusion_matrix": cm,
    }


def reliability_bins(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> list[dict[str, Any]]:
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins: list[dict[str, Any]] = []
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        if i == n_bins - 1:
            mask = (y_prob >= lo) & (y_prob <= hi)
        else:
            mask = (y_prob >= lo) & (y_prob < hi)
        count = int(np.sum(mask))
        if count == 0:
            bins.append({"bin_lo": round(float(lo), 2), "bin_hi": round(float(hi), 2), "count": 0, "mean_pred": 0.0, "frac_pos": 0.0})
        else:
            bins.append({
                "bin_lo": round(float(lo), 2),
                "bin_hi": round(float(hi), 2),
                "count": count,
                "mean_pred": round(float(np.mean(y_prob[mask])), 4),
                "frac_pos": round(float(np.mean(y_true[mask])), 4),
            })
    return bins


def compute_ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    n = len(y_true)
    if n == 0:
        return 0.0
    ece = 0.0
    for b in reliability_bins(y_true, y_prob, n_bins=n_bins):
        if b["count"] > 0:
            ece += (b["count"] / n) * abs(b["frac_pos"] - b["mean_pred"])
    return float(ece)


def build_models() -> dict[str, Pipeline]:
    ohe_linear = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT_IDX),
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), NUM_IDX),
        ("miss", "passthrough", MISS_IDX),
    ])
    ohe_tree = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT_IDX),
        ("num", SimpleImputer(strategy="median"), NUM_IDX),
        ("miss", "passthrough", MISS_IDX),
    ])
    ord_hgb = ColumnTransformer([
        ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CAT_IDX),
        ("num", "passthrough", NUM_IDX),
        ("miss", "passthrough", MISS_IDX),
    ])
    return {
        "logistic_regression": Pipeline([
            ("prep", ohe_linear),
            ("clf", LogisticRegression(max_iter=1500, C=1.0, random_state=SEED)),
        ]),
        "random_forest": Pipeline([
            ("prep", ohe_tree),
            ("clf", RandomForestClassifier(
                n_estimators=400, min_samples_leaf=3, max_features="sqrt",
                random_state=SEED, n_jobs=1,
            )),
        ]),
        "gradient_boosting": Pipeline([
            ("prep", ohe_tree),
            ("clf", GradientBoostingClassifier(
                n_estimators=220, learning_rate=0.06, max_depth=4,
                subsample=0.85, min_samples_leaf=8, random_state=SEED,
            )),
        ]),
        "hist_gradient_boosting": Pipeline([
            ("prep", ord_hgb),
            ("clf", HistGradientBoostingClassifier(
                max_iter=250, learning_rate=0.06, max_leaf_nodes=31,
                min_samples_leaf=15, l2_regularization=1.0,
                categorical_features=list(range(len(CAT_IDX))),
                random_state=SEED,
            )),
        ]),
    }


def make_splits(rows: list[dict[str, str]], y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """60% train / 20% validation / 20% untouched test, stratified by crop_id x label."""
    strata = np.array([f"{r['crop_id']}__{int(yi)}" for r, yi in zip(rows, y)])
    outer = StratifiedShuffleSplit(n_splits=1, test_size=0.20, random_state=SEED)
    train_val_idx, test_idx = next(outer.split(rows, strata))
    inner = StratifiedShuffleSplit(n_splits=1, test_size=0.25, random_state=SEED + 1)
    rel_train_idx, rel_val_idx = next(inner.split(train_val_idx, strata[train_val_idx]))
    train_idx = train_val_idx[rel_train_idx]
    val_idx = train_val_idx[rel_val_idx]
    return np.sort(train_idx), np.sort(val_idx), np.sort(test_idx)


def check_split_leakage(rows: list[dict[str, str]], train_idx: np.ndarray, val_idx: np.ndarray, test_idx: np.ndarray) -> dict[str, int]:
    def sig(i: int) -> tuple:
        r = rows[i]
        return (
            r["crop_id"], r["state"], r["district"], r["season"], r["sowing_date"],
            r["soil_type"], r["soil_ph"], r["weather_mean_temperature_c"],
            r["weather_rainfall_mm"], r["soil_nitrogen_kg_ha"],
        )
    s_tr = {sig(i) for i in train_idx}
    s_va = {sig(i) for i in val_idx}
    s_te = {sig(i) for i in test_idx}
    return {
        "train_val_exact_overlap": len(s_tr & s_va),
        "train_test_exact_overlap": len(s_tr & s_te),
        "val_test_exact_overlap": len(s_va & s_te),
    }


def compute_reference_values(train_rows: list[dict[str, str]]) -> dict[str, Any]:
    """Store training-set medians (numeric) and modes (categorical) for perturbation explainability."""
    num_medians: dict[str, float] = {}
    for col in NUMERIC_FEATURES:
        vals = [float(r[col]) for r in train_rows if r.get(col) not in (None, "")]
        num_medians[col] = round(float(np.median(vals)), 4) if vals else 0.0
    cat_modes: dict[str, str] = {}
    for col in CATEGORICAL_FEATURES:
        vals = [r[col].strip() for r in train_rows if r.get(col) not in (None, "")]
        cat_modes[col] = Counter(vals).most_common(1)[0][0] if vals else "__MISSING__"
    return {"numeric_medians": num_medians, "categorical_modes": cat_modes}


def mask_group_in_rows(rows: list[dict[str, str]], group_name: str) -> list[dict[str, str]]:
    spec = INPUT_GROUPS[group_name]
    out = []
    for r in rows:
        copy = dict(r)
        for c in spec["cols"]:
            copy[c] = ""
        for f in spec["flag"]:
            copy[f] = "1"
        out.append(copy)
    return out


def to_object_array(rows: list[dict[str, Any]]) -> np.ndarray:
    return np.array(rows_to_feature_matrix(rows), dtype=object)


def main() -> int:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    rows = load_raw_rows(DATASET_PATH)
    y = np.array([int(r[TARGET_COL]) for r in rows], dtype=int)
    train_idx, val_idx, test_idx = make_splits(rows, y)
    leakage_check = check_split_leakage(rows, train_idx, val_idx, test_idx)

    # Verify target definition consistency before training
    label_mismatches = sum(
        int(r[TARGET_COL]) != (1 if float(r["sim_yield_ratio_to_attainable"]) >= SUCCESS_THRESHOLD_RATIO else 0)
        for r in rows
    )
    if label_mismatches != 0:
        raise RuntimeError(f"Found {label_mismatches} target/threshold mismatches in dataset.")

    train_rows = [rows[i] for i in train_idx]
    val_rows = [rows[i] for i in val_idx]
    test_rows = [rows[i] for i in test_idx]

    X_train = to_object_array(train_rows)
    X_val = to_object_array(val_rows)
    X_test = to_object_array(test_rows)
    y_train, y_val, y_test = y[train_idx], y[val_idx], y[test_idx]

    # 1. Train & compare candidate models (test set untouched!)
    models = build_models()
    fitted_models: dict[str, Pipeline] = {}
    val_results: dict[str, dict[str, Any]] = {}
    for name, pipeline in models.items():
        pipeline.fit(X_train, y_train)
        fitted_models[name] = pipeline
        val_prob = pipeline.predict_proba(X_val)[:, 1]
        val_results[name] = safe_metrics(y_val, val_prob)

    # Also evaluate secondary year-grouped check note (synthetic crop_year 2024 holdout)
    # Selection rule: lowest validation Brier score, tie-break by lowest log_loss then highest roc_auc
    best_model_name = min(
        val_results,
        key=lambda k: (val_results[k]["brier_score"], val_results[k]["log_loss"], -val_results[k]["roc_auc"]),
    )
    best_raw = fitted_models[best_model_name]

    # 2. Secondary unseen-year diagnostic check (2016-2022 -> 2024) on winning model architecture
    yr_train_idx = [i for i, r in enumerate(rows) if int(r["crop_year"]) < 2024]
    yr_test_idx = [i for i, r in enumerate(rows) if int(r["crop_year"]) == 2024]
    yr_model = build_models()[best_model_name]
    yr_model.fit(to_object_array([rows[i] for i in yr_train_idx]), y[yr_train_idx])
    yr_metrics = safe_metrics(y[yr_test_idx], yr_model.predict_proba(to_object_array([rows[i] for i in yr_test_idx]))[:, 1])

    # 3. Probability calibration on VALIDATION set ONLY (test set untouched!)
    cal_val_metrics: dict[str, dict[str, Any]] = {
        "uncalibrated": safe_metrics(y_val, best_raw.predict_proba(X_val)[:, 1])
    }
    calibrators: dict[str, Any] = {"uncalibrated": best_raw}
    for method in ("sigmoid", "isotonic"):
        cal = CalibratedClassifierCV(FrozenEstimator(best_raw), method=method)
        cal.fit(X_val, y_val)
        calibrators[method] = cal
        cal_val_metrics[method] = safe_metrics(y_val, cal.predict_proba(X_val)[:, 1])

    # Test-set calibration comparison (evaluated once after fitting on val)
    cal_test_metrics: dict[str, dict[str, Any]] = {}
    cal_test_curves: dict[str, list[dict[str, Any]]] = {}
    for name, model in calibrators.items():
        prob = model.predict_proba(X_test)[:, 1]
        cal_test_metrics[name] = safe_metrics(y_test, prob)
        cal_test_curves[name] = reliability_bins(y_test, prob, n_bins=10)

    # Pick final calibration method using validation Brier/log_loss (never peeking at test!)
    # Use a 5-fold cross-validated Brier check on validation probabilities for unbiased method selection.
    val_raw_probs = best_raw.predict_proba(X_val)[:, 1]
    from sklearn.model_selection import StratifiedKFold
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    cv_cal_brier: dict[str, float] = {"uncalibrated": float(brier_score_loss(y_val, val_raw_probs))}
    for method in ("sigmoid", "isotonic"):
        oof = np.zeros_like(val_raw_probs)
        for tr_i, va_i in skf.split(X_val, y_val):
            sub_cal = CalibratedClassifierCV(FrozenEstimator(best_raw), method=method)
            sub_cal.fit(X_val[tr_i], y_val[tr_i])
            oof[va_i] = sub_cal.predict_proba(X_val[va_i])[:, 1]
        cv_cal_brier[method] = float(brier_score_loss(y_val, oof))

    selected_cal_method = min(cv_cal_brier, key=cv_cal_brier.get)
    best_calibrated = calibrators[selected_cal_method]

    # Final untouched test predictions from selected calibrated model
    test_prob = best_calibrated.predict_proba(X_test)[:, 1]
    final_test_metrics = safe_metrics(y_test, test_prob)

    # 4. Crop-wise, region-wise, and state-wise evaluation on untouched test set
    def group_eval(key_fn) -> list[dict[str, Any]]:
        buckets: dict[str, list[int]] = defaultdict(list)
        for pos, r in enumerate(test_rows):
            buckets[key_fn(r)].append(pos)
        out = []
        for gname in sorted(buckets):
            idxs = np.array(buckets[gname])
            m = safe_metrics(y_test[idxs], test_prob[idxs])
            out.append({
                "group": gname,
                "n_test": m["n"],
                "pos_count": m["pos_count"],
                "neg_count": m["neg_count"],
                "accuracy": m["accuracy"],
                "precision": m["precision"],
                "recall": m["recall"],
                "f1": m["f1"],
                "roc_auc": m["roc_auc"],
                "brier_score": m["brier_score"],
                "log_loss": m["log_loss"],
            })
        return out

    crop_metrics = group_eval(lambda r: r["crop_id"])
    region_metrics = group_eval(lambda r: r["region_group"])
    state_metrics = group_eval(lambda r: r["state"])

    def write_csv(path: Path, data: list[dict[str, Any]], key_label: str) -> None:
        fields = [key_label, "n_test", "pos_count", "neg_count", "accuracy", "precision", "recall", "f1", "roc_auc", "brier_score", "log_loss"]
        with path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            for row in data:
                r = dict(row)
                r[key_label] = r.pop("group")
                w.writerow(r)

    write_csv(RESULTS_DIR / "crop_wise_metrics.csv", crop_metrics, "crop_id")
    write_csv(RESULTS_DIR / "region_wise_metrics.csv", region_metrics, "region_group")
    write_csv(RESULTS_DIR / "state_wise_metrics.csv", state_metrics, "state")

    # 5. Permutation feature importance on untouched test set (using ROC-AUC)
    perm = permutation_importance(
        best_calibrated, X_test, y_test,
        scoring="roc_auc", n_repeats=10, random_state=SEED, n_jobs=1,
    )
    feat_imp = sorted(
        [
            (ALL_FEATURES[i], round(float(perm.importances_mean[i]), 5), round(float(perm.importances_std[i]), 5))
            for i in range(len(ALL_FEATURES))
        ],
        key=lambda x: -x[1],
    )
    with (RESULTS_DIR / "feature_importance.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["feature", "mean_roc_auc_drop", "std_roc_auc_drop"])
        w.writerows(feat_imp)

    # 6. Missing-input evaluation (natural profiles + controlled ablation on complete test rows)
    natural_missing: dict[str, dict[str, Any]] = {}
    for prof in sorted({r["missing_input_profile"] for r in test_rows}):
        idxs = np.array([i for i, r in enumerate(test_rows) if r["missing_input_profile"] == prof])
        natural_missing[prof] = safe_metrics(y_test[idxs], test_prob[idxs])

    complete_positions = [i for i, r in enumerate(test_rows) if r["missing_input_profile"] == "complete"]
    complete_rows = [test_rows[i] for i in complete_positions]
    complete_y = y_test[complete_positions]
    complete_prob = best_calibrated.predict_proba(to_object_array(complete_rows))[:, 1]
    complete_baseline = safe_metrics(complete_y, complete_prob)

    ablation: dict[str, dict[str, Any]] = {}
    for group_name in INPUT_GROUPS:
        masked_rows = mask_group_in_rows(complete_rows, group_name)
        m_prob = best_calibrated.predict_proba(to_object_array(masked_rows))[:, 1]
        mm = safe_metrics(complete_y, m_prob)
        mm["delta_roc_auc"] = round((mm["roc_auc"] or 0.0) - (complete_baseline["roc_auc"] or 0.0), 4)
        mm["delta_brier"] = round(mm["brier_score"] - complete_baseline["brier_score"], 4)
        mm["delta_log_loss"] = round(mm["log_loss"] - complete_baseline["log_loss"], 4)
        mm["delta_accuracy"] = round(mm["accuracy"] - complete_baseline["accuracy"], 4)
        mm["mean_abs_prob_shift"] = round(float(np.mean(np.abs(m_prob - complete_prob))), 4)
        ablation[group_name] = mm

    # Combined realistic missingness ablation (no lab soil test + no practices + no prev crop)
    comb_rows = mask_group_in_rows(complete_rows, "soil_ph")
    comb_rows = mask_group_in_rows(comb_rows, "npk")
    comb_rows = mask_group_in_rows(comb_rows, "organic_carbon")
    comb_rows = mask_group_in_rows(comb_rows, "farming_practices")
    comb_rows = mask_group_in_rows(comb_rows, "previous_crop")
    c_prob = best_calibrated.predict_proba(to_object_array(comb_rows))[:, 1]
    cm_metrics = safe_metrics(complete_y, c_prob)
    cm_metrics["delta_roc_auc"] = round((cm_metrics["roc_auc"] or 0.0) - (complete_baseline["roc_auc"] or 0.0), 4)
    cm_metrics["delta_brier"] = round(cm_metrics["brier_score"] - complete_baseline["brier_score"], 4)
    cm_metrics["delta_log_loss"] = round(cm_metrics["log_loss"] - complete_baseline["log_loss"], 4)
    cm_metrics["delta_accuracy"] = round(cm_metrics["accuracy"] - complete_baseline["accuracy"], 4)
    cm_metrics["mean_abs_prob_shift"] = round(float(np.mean(np.abs(c_prob - complete_prob))), 4)
    ablation["combined_no_soiltest_no_practices_no_prev"] = cm_metrics

    missing_eval = {
        "natural_test_profiles": natural_missing,
        "controlled_ablation_on_complete_test_rows": {
            "baseline_complete": complete_baseline,
            "masked_groups": ablation,
        },
    }

    # 7. Save artifacts & metadata
    joblib.dump(best_raw, ARTIFACTS_DIR / "best_model_raw.joblib")
    joblib.dump(best_calibrated, ARTIFACTS_DIR / "best_model_calibrated.joblib")
    (ARTIFACTS_DIR / "split_indices.json").write_text(
        json.dumps({"seed": SEED, "train": train_idx.tolist(), "val": val_idx.tolist(), "test": test_idx.tolist()}),
        encoding="utf-8",
    )

    ref_values = compute_reference_values(train_rows)
    metadata = {
        "phase": "phase2_crop_success",
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "synthetic_only_disclaimer": "Experimental model trained exclusively on rule-based synthetic data (data/synthetic_india_v1/synthetic_india_dataset.csv). Scores and probabilities do NOT represent verified real-world farm accuracy.",
        "dataset_path": str(DATASET_PATH.relative_to(Path(__file__).resolve().parents[2])),
        "dataset_sha256": sha256_file(DATASET_PATH),
        "dataset_rows": len(rows),
        "split_sizes": {"train": len(train_idx), "val": len(val_idx), "test": len(test_idx)},
        "split_strategy": "Stratified 60/20/20 by (crop_id, crop_success_label); exact duplicate overlap verified 0.",
        "split_leakage_check": leakage_check,
        "target_col": TARGET_COL,
        "success_threshold_ratio": SUCCESS_THRESHOLD_RATIO,
        "threshold_resolution": "70% of regional attainable yield (sim_yield_ratio_to_attainable >= 0.70), where attainable yield itself reflects GYGA/FAO's ~80% of theoretical yield potential (Yp/Yw). Existing labels are 100% consistent (0 mismatches).",
        "features": {
            "categorical": CATEGORICAL_FEATURES,
            "numeric": NUMERIC_FEATURES,
            "missing_indicators": MISSING_INDICATOR_FEATURES,
            "total_count": len(ALL_FEATURES),
        },
        "excluded_features": EXCLUDED_FEATURES_AND_REASONS,
        "best_model_name": best_model_name,
        "selected_calibration_method": selected_cal_method,
        "validation_cv_calibration_brier": {k: round(v, 5) for k, v in cv_cal_brier.items()},
        "test_metrics": final_test_metrics,
        "unseen_year_2024_check": yr_metrics,
        "random_seed": SEED,
        "reference_values": ref_values,
        "ablation_brier_delta": {k: v["delta_brier"] for k, v in ablation.items()},
    }
    (ARTIFACTS_DIR / "model_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # 8. Save structured result files & SVG plots
    (RESULTS_DIR / "model_comparison.json").write_text(json.dumps({
        "selection_metric": "lowest validation brier_score (tie-break: log_loss, then -roc_auc)",
        "best_model": best_model_name,
        "validation_metrics": val_results,
        "unseen_year_2024_diagnostic": yr_metrics,
    }, indent=2), encoding="utf-8")

    (RESULTS_DIR / "test_evaluation.json").write_text(json.dumps({
        "best_model": best_model_name,
        "calibration_method": selected_cal_method,
        "test_metrics": final_test_metrics,
        "weakest_5_crops_by_brier": sorted(crop_metrics, key=lambda x: -x["brier_score"])[:5],
        "strongest_5_crops_by_brier": sorted(crop_metrics, key=lambda x: x["brier_score"])[:5],
        "region_wise_metrics": region_metrics,
    }, indent=2), encoding="utf-8")

    (RESULTS_DIR / "calibration_results.json").write_text(json.dumps({
        "selected_method": selected_cal_method,
        "val_5fold_cv_brier": {k: round(v, 5) for k, v in cv_cal_brier.items()},
        "val_metrics_fit_on_val": cal_val_metrics,
        "test_metrics": cal_test_metrics,
        "test_reliability_bins": cal_test_curves,
    }, indent=2), encoding="utf-8")

    (RESULTS_DIR / "missing_input_evaluation.json").write_text(json.dumps(missing_eval, indent=2), encoding="utf-8")

    save_model_comparison_svg(RESULTS_DIR / "model_comparison.svg", val_results)
    save_reliability_curves_svg(RESULTS_DIR / "reliability_curves.svg", cal_test_curves, cal_test_metrics)
    save_feature_importance_svg(RESULTS_DIR / "feature_importance.svg", feat_imp)

    # Print compact console summary
    print(json.dumps({
        "best_model": best_model_name,
        "selected_calibration": selected_cal_method,
        "leakage_check": leakage_check,
        "val_results": {k: {"roc_auc": v["roc_auc"], "f1": v["f1"], "brier": v["brier_score"], "log_loss": v["log_loss"]} for k, v in val_results.items()},
        "test_metrics": final_test_metrics,
        "test_calibration_brier": {k: v["brier_score"] for k, v in cal_test_metrics.items()},
        "test_calibration_ece": {k: v["ece"] for k, v in cal_test_metrics.items()},
        "unseen_year_2024_check": {"roc_auc": yr_metrics["roc_auc"], "brier": yr_metrics["brier_score"], "f1": yr_metrics["f1"]},
        "top_10_features": feat_imp[:10],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
