"""
Ring Buffer - in-memory price snapshot storage.

Stores the last N snapshots per token as a Polars DataFrame
for vectorized analysis. This is the hot-path data structure.
"""

from typing import Dict, List, Optional
from datetime import datetime
from collections import deque

import polars as pl

from wrdex.models.schemas import PriceSnapshot


class RingBuffer:
    """
    In-memory ring buffer for price snapshots.

    Stores up to `max_size` snapshots and provides
    Polars DataFrame views for analysis.
    """

    def __init__(self, max_size: int = 10000):
        self.max_size = max_size
        self._buffer: deque = deque(maxlen=max_size)

    def append(self, snapshots: List[PriceSnapshot]) -> None:
        """Append new snapshots to the buffer."""
        for snap in snapshots:
            self._buffer.append(snap.model_dump())

    def to_dataframe(self) -> pl.DataFrame:
        """Convert buffer to Polars DataFrame."""
        if not self._buffer:
            return pl.DataFrame()
        return pl.DataFrame(list(self._buffer))

    def get_latest_by_token(self) -> Dict[str, pl.DataFrame]:
        """Get latest snapshot per token, grouped."""
        df = self.to_dataframe()
        if df.is_empty():
            return {}

        result = {}
        for token in df["token_symbol"].unique().to_list():
            token_df = df.filter(pl.col("token_symbol") == token)
            result[token] = token_df

        return result

    def get_spread_history(
        self,
        token: str,
        window_minutes: int = 60,
    ) -> pl.DataFrame:
        """
        Get historical spreads for a token.

        Returns a DataFrame with max spread per timestamp.
        """
        df = self.to_dataframe()
        if df.is_empty():
            return pl.DataFrame()

        token_df = df.filter(pl.col("token_symbol") == token)
        if token_df.is_empty():
            return pl.DataFrame()

        # Group by timestamp, compute min/max price
        spread_df = (
            token_df
            .group_by("timestamp")
            .agg([
                pl.col("price_usd").min().alias("min_price"),
                pl.col("price_usd").max().alias("max_price"),
                pl.col("dex").count().alias("dex_count"),
            ])
            .with_columns([
                ((pl.col("max_price") - pl.col("min_price")) / pl.col("min_price") * 10000)
                .cast(pl.Int32)
                .alias("spread_bps"),
            ])
            .sort("timestamp")
        )

        return spread_df

    def __len__(self) -> int:
        return len(self._buffer)
