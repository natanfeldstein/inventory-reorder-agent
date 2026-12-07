"""Tests for src/data.py: sku normalization, loading and on-demand generation (D12)."""

import pandas as pd
import pytest

from data.generate import FILES
from src import data


@pytest.mark.parametrize(("raw", "expected"), [(" sku-017 ", "SKU-017"), ("SKU-017", "SKU-017")])
def test_normalize_sku(raw, expected):
    assert data.normalize_sku(raw) == expected


@pytest.mark.parametrize("bad", [None, 17, "", "  ", True])
def test_normalize_sku_rejects_bad_values(bad):
    with pytest.raises(ValueError):
        data.normalize_sku(bad)


def test_ensure_data_generates_missing_files(tmp_path):
    target = tmp_path / "data"
    data.ensure_data(target)
    for name in FILES:
        assert (target / name).exists()


def test_ensure_data_does_not_overwrite_existing_files(tmp_path):
    target = tmp_path / "data"
    data.ensure_data(target)
    pr = target / "purchase_requests.csv"
    pr.write_text(pr.read_text() + "PR-0001,2026-12-07T10:00:00,SKU-001,5,test,0.95,draft\n")
    data.ensure_data(target)
    assert "PR-0001" in pr.read_text()


def test_reference_date_is_last_demand_date(tmp_path):
    target = tmp_path / "data"
    data.ensure_data(target)
    assert data.reference_date(target) == pd.Timestamp("2026-11-30")


def test_load_stock_history_for_one_sku(tmp_path):
    target = tmp_path / "data"
    data.ensure_data(target)
    history = data.load_stock_history("sku-038", target)
    assert len(history) == 10
    assert set(history["sku"]) == {"SKU-038"}
