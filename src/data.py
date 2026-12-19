"""Data access for the tools and the UI (architecture §2; decisions D3, D12).

Reads the generated CSV files. If they are missing (they are not committed, D12),
ensure_data() rebuilds them with data/generate.py and seed 42.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from data.generate import FILES, generate

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def resolve_dir(data_dir: str | Path | None) -> Path:
    """Use the given directory, or the repo's data/ folder."""
    return Path(data_dir) if data_dir is not None else DATA_DIR


def ensure_data(data_dir: str | Path | None = None) -> Path:
    """Generate the data files if any is missing. Existing files are never overwritten."""
    path = resolve_dir(data_dir)
    if not all((path / name).exists() for name in FILES):
        generate(seed=42, out_dir=path)
    return path


def normalize_sku(value: object) -> str:
    """strip + upper (spec R0.4). Raises ValueError for non-strings and empty strings."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("sku must be a non-empty string such as 'SKU-017'")
    return value.strip().upper()


def load_items(data_dir: str | Path | None = None) -> pd.DataFrame:
    return pd.read_csv(resolve_dir(data_dir) / "items.csv")


def load_stock(data_dir: str | Path | None = None) -> pd.DataFrame:
    return pd.read_csv(resolve_dir(data_dir) / "stock.csv")


def load_demand(data_dir: str | Path | None = None) -> pd.DataFrame:
    return pd.read_csv(resolve_dir(data_dir) / "demand.csv", parse_dates=["date"])


def reference_date(data_dir: str | Path | None = None) -> pd.Timestamp:
    """The last date in demand.csv (D3), not today's date."""
    return load_demand(data_dir)["date"].max()


def load_stock_history(sku: str, data_dir: str | Path | None = None) -> pd.DataFrame:
    """End-of-day stock for one sku, for the U10 chart only (D11). No calculation."""
    history = pd.read_csv(resolve_dir(data_dir) / "stock_history.csv", parse_dates=["date"])
    return history[history["sku"] == normalize_sku(sku)].reset_index(drop=True)
