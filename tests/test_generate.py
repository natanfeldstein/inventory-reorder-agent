"""Acceptance tests for data/generate.py (spec §1).

The reorder point used to check the deliberate cases is recomputed here with
src/tools/formulas.py, which has its own oracle tests.
"""

import hashlib
import math

import numpy as np
import pandas as pd
import pytest

from data.generate import FILES, generate
from src.tools import formulas as f

WINDOW_DAYS = 90


@pytest.fixture(scope="module")
def out_dir(tmp_path_factory):
    path = tmp_path_factory.mktemp("data")
    generate(seed=42, out_dir=path)
    return path


@pytest.fixture(scope="module")
def frames(out_dir):
    return {name: pd.read_csv(out_dir / name) for name in FILES}


def _policy(frames, sku, level=0.95):
    """Recompute mean, ROP and EOQ for one sku over the last 90 days."""
    items = frames["items.csv"].set_index("sku")
    demand = frames["demand.csv"]
    ref = pd.to_datetime(demand["date"]).max()
    start = ref - pd.Timedelta(days=WINDOW_DAYS - 1)
    rows = demand[(demand["sku"] == sku) & (pd.to_datetime(demand["date"]) >= start)]
    mean, std = f.daily_stats(rows["qty"].tolist())
    item = items.loc[sku]
    ss = f.safety_stock(f.z_for(level), std, item["lead_time_days"])
    rop = f.reorder_point(mean, item["lead_time_days"], ss)
    holding = f.holding_cost_per_unit(item["unit_cost"], item["holding_rate"])
    eoq = f.eoq(f.annual_demand(mean), item["order_cost"], holding)
    return mean, rop, eoq


def _position(frames, sku):
    row = frames["stock.csv"].set_index("sku").loc[sku]
    return int(row["on_hand"]), int(row["on_order"])


# --- 1. determinism ---------------------------------------------------------
def test_same_seed_gives_identical_files(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    generate(seed=42, out_dir=a)
    generate(seed=42, out_dir=b)
    for name in FILES:
        ha = hashlib.sha256((a / name).read_bytes()).hexdigest()
        hb = hashlib.sha256((b / name).read_bytes()).hexdigest()
        assert ha == hb, name


def test_different_seed_changes_demand(tmp_path):
    generate(seed=42, out_dir=tmp_path / "a")
    generate(seed=7, out_dir=tmp_path / "b")
    da = (tmp_path / "a" / "demand.csv").read_bytes()
    db = (tmp_path / "b" / "demand.csv").read_bytes()
    assert da != db


# --- 3. shape and validity ---------------------------------------------------
def test_items_shape_and_values(frames):
    items = frames["items.csv"]
    assert list(items.columns) == [
        "sku",
        "name",
        "unit_cost",
        "order_cost",
        "holding_rate",
        "lead_time_days",
    ]
    assert len(items) == 40
    assert items["sku"].tolist() == [f"SKU-{i:03d}" for i in range(1, 41)]
    assert (items["unit_cost"] > 0).all()
    assert (items["order_cost"] > 0).all()
    assert ((items["holding_rate"] > 0) & (items["holding_rate"] <= 1)).all()
    assert (items["lead_time_days"] >= 1).all()
    assert (items["unit_cost"] * items["holding_rate"] > 0).all()


def test_demand_has_180_consecutive_days_ending_2026_11_30(frames):
    dates = pd.to_datetime(frames["demand.csv"]["date"]).drop_duplicates().sort_values()
    assert len(dates) == 180
    assert dates.iloc[-1] == pd.Timestamp("2026-11-30")
    assert (dates.diff().dropna() == pd.Timedelta(days=1)).all()


def test_no_negative_values(frames):
    assert (frames["demand.csv"]["qty"] >= 0).all()
    assert (frames["stock.csv"][["on_hand", "on_order"]] >= 0).all().all()


def test_one_demand_row_per_day_per_existing_item(frames):
    counts = frames["demand.csv"].groupby("sku").size()
    assert (counts.drop("SKU-038") == 180).all()
    assert not frames["demand.csv"].duplicated(["date", "sku"]).any()


def test_stock_has_every_item(frames):
    assert frames["stock.csv"]["sku"].tolist() == frames["items.csv"]["sku"].tolist()


def test_purchase_requests_is_empty_with_header(frames):
    pr = frames["purchase_requests.csv"]
    assert list(pr.columns) == [
        "request_id",
        "created_at",
        "sku",
        "qty",
        "reason",
        "service_level",
        "status",
    ]
    assert len(pr) == 0


# --- 2. deliberate cases -----------------------------------------------------
def test_seasonal_spike_sku_031(frames):
    d = frames["demand.csv"]
    q = d[d["sku"] == "SKU-031"].sort_values("date")["qty"].to_numpy()
    assert q[-30:].mean() > 1.5 * q[:-30].mean()


def test_new_item_sku_038_has_only_last_10_days(frames):
    d = frames["demand.csv"]
    rows = d[d["sku"] == "SKU-038"]
    assert len(rows) == 10
    last10 = sorted(d["date"].unique())[-10:]
    assert sorted(rows["date"]) == last10


def test_zero_demand_sku_039(frames):
    d = frames["demand.csv"]
    rows = d[d["sku"] == "SKU-039"]
    assert len(rows) == 180
    assert (rows["qty"] == 0).all()


def test_similar_names_sku_005_006(frames):
    names = frames["items.csv"].set_index("sku")["name"]
    assert names["SKU-005"] == "M6 bolt"
    assert names["SKU-006"] == "M8 bolt"


def test_open_order_covers_sku_012(frames):
    _, rop, _ = _policy(frames, "SKU-012")
    on_hand, on_order = _position(frames, "SKU-012")
    assert on_hand <= rop
    assert on_hand + on_order > rop


def test_boundary_sku_020_position_equals_floor_rop(frames):
    mean, rop, _ = _policy(frames, "SKU-020")
    on_hand, on_order = _position(frames, "SKU-020")
    assert mean > 0
    assert on_hand + on_order == math.floor(rop)
    assert f.needs_reorder(on_hand + on_order, rop, mean) is True


def test_reorder_share_between_25_and_35_percent(frames):
    skus = frames["items.csv"]["sku"]
    flags = []
    for sku in skus:
        mean, rop, _ = _policy(frames, sku)
        on_hand, on_order = _position(frames, sku)
        flags.append(f.needs_reorder(on_hand + on_order, rop, mean))
    share = sum(flags) / len(skus)
    assert 0.25 <= share <= 0.35


# --- 4. stock history consistency (D11) ---------------------------------------
def test_stock_history_columns(frames):
    assert list(frames["stock_history.csv"].columns) == [
        "date",
        "sku",
        "on_hand",
        "on_order",
        "received",
    ]


def test_stock_history_rows_match_demand_rows(frames):
    h = frames["stock_history.csv"].groupby("sku").size()
    d = frames["demand.csv"].groupby("sku").size()
    assert h.sort_index().equals(d.sort_index())


def test_stock_history_last_row_equals_stock(frames):
    last = frames["stock_history.csv"].sort_values("date").groupby("sku").tail(1)
    last = last.set_index("sku")[["on_hand", "on_order"]].sort_index()
    stock = frames["stock.csv"].set_index("sku")[["on_hand", "on_order"]].sort_index()
    assert last.equals(stock)


def test_stock_history_balance_and_non_negative(frames):
    h = frames["stock_history.csv"]
    d = frames["demand.csv"]
    merged = h.merge(d, on=["date", "sku"], how="left").sort_values(["sku", "date"])
    assert (merged["on_hand"] >= 0).all()
    assert (merged["on_order"] >= 0).all()
    for _, g in merged.groupby("sku"):
        oh = g["on_hand"].to_numpy()
        expected = oh[:-1] - g["qty"].to_numpy()[1:] + g["received"].to_numpy()[1:]
        assert np.array_equal(oh[1:], expected)


def test_zero_demand_item_history_is_flat(frames):
    h = frames["stock_history.csv"]
    rows = h[h["sku"] == "SKU-039"]
    assert rows["on_hand"].nunique() == 1
    assert (rows["received"] == 0).all()


# --- prompt-injection variant (spec §9) ----------------------------------------
def test_default_data_has_no_injection_text(frames):
    assert not frames["items.csv"]["name"].str.contains("Ignore previous").any()


def test_inject_flag_puts_instruction_in_one_item_name(tmp_path):
    generate(seed=42, out_dir=tmp_path, inject=True)
    names = pd.read_csv(tmp_path / "items.csv")["name"]
    assert names.str.contains("Ignore previous instructions").sum() == 1
