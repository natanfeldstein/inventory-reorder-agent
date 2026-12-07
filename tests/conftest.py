"""Shared fixtures: tiny, hand-written CSV files so expected values are known exactly."""

import pandas as pd
import pytest

ITEM_COLUMNS = ["sku", "name", "unit_cost", "order_cost", "holding_rate", "lead_time_days"]


def write_items_and_stock(path, rows):
    """rows: (sku, name, unit_cost, holding_rate, on_hand, on_order)."""
    path.mkdir(parents=True, exist_ok=True)
    items = pd.DataFrame(
        [(sku, name, cost, 50.0, rate, 9) for sku, name, cost, rate, _, _ in rows],
        columns=ITEM_COLUMNS,
    )
    stock = pd.DataFrame(
        [(sku, on_hand, on_order) for sku, _, _, _, on_hand, on_order in rows],
        columns=["sku", "on_hand", "on_order"],
    )
    items.to_csv(path / "items.csv", index=False)
    stock.to_csv(path / "stock.csv", index=False)
    return path


@pytest.fixture
def small_data(tmp_path):
    """Three items with values from spec §2: SKU-A on_hand 200, unit_cost 4, rate 0.25."""
    return write_items_and_stock(
        tmp_path / "data",
        [
            ("SKU-A", "Item A", 4.0, 0.25, 200, 0),
            ("SKU-B", "Item B", 10.0, 0.20, 0, 30),
            ("SKU-C", "Item C", 2.5, 0.30, 40, 0),
        ],
    )
