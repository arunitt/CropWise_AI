"""Leakage-safe group splitting (by scenario_id) and preprocessing builders for the Yield Prediction model."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from config.feature_config import (
    ALL_FEATURES,
    CATEGORICAL_FEATURES,
    GROUP_COL,
    NUMERIC_FEATURES,
    rows_to_feature_matrix,
)

CAT_IDX = list(range(len(CATEGORICAL_FEATURES)))
NUM_IDX = list(range(len(CATEGORICAL_FEATURES), len(ALL_FEATURES)))


def make_group_splits(
    rows: list[dict[str, str]],
    seed: int = 42,
    val_frac_of_all: float = 0.20,
    test_frac_of_all: float = 0.20,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Split strictly by scenario_id into 60% train / 20% val / 20% untouched test.

    Guarantees both paired records (before_sowing & during_growth) stay together.
    """
    groups = np.array([r[GROUP_COL] for r in rows])
    outer = GroupShuffleSplit(n_splits=1, test_size=test_frac_of_all, random_state=seed)
    train_val_idx, test_idx = next(outer.split(rows, groups=groups))

    inner_val_frac = val_frac_of_all / (1.0 - test_frac_of_all)
    inner = GroupShuffleSplit(n_splits=1, test_size=inner_val_frac, random_state=seed + 1)
    rel_train_idx, rel_val_idx = next(inner.split(train_val_idx, groups=groups[train_val_idx]))
    train_idx = train_val_idx[rel_train_idx]
    val_idx = train_val_idx[rel_val_idx]

    # Assert strict zero group overlap
    g_tr = set(groups[train_idx])
    g_va = set(groups[val_idx])
    g_te = set(groups[test_idx])
    assert not (g_tr & g_va), "scenario_id leaked between train and val!"
    assert not (g_tr & g_te), "scenario_id leaked between train and test!"
    assert not (g_va & g_te), "scenario_id leaked between val and test!"
    return np.sort(train_idx), np.sort(val_idx), np.sort(test_idx)


def build_preprocessor(kind: str) -> ColumnTransformer:
    if kind == "linear":
        return ColumnTransformer([
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=True), CAT_IDX),
            ("num", Pipeline([
                ("imp", SimpleImputer(strategy="median", add_indicator=True)),
                ("sc", StandardScaler()),
            ]), NUM_IDX),
        ])
    if kind == "tree_ohe":
        return ColumnTransformer([
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT_IDX),
            ("num", SimpleImputer(strategy="median", add_indicator=True), NUM_IDX),
        ])
    if kind == "hgb":
        return ColumnTransformer([
            ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CAT_IDX),
            ("num", "passthrough", NUM_IDX),
        ])
    raise ValueError(f"Unknown preprocessor kind: {kind}")


def to_object_array(rows: list[dict[str, Any]]) -> np.ndarray:
    return np.array(rows_to_feature_matrix(rows), dtype=object)
