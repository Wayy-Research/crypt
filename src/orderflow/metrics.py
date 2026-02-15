"""
Orderflow metrics for detecting breakouts and anomalies.

This module provides functions to calculate various orderflow metrics
that can indicate potential breakouts or unusual market activity.
"""

import numpy as np
import polars as pl
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass


@dataclass
class OrderflowSnapshot:
    """
    Single orderflow snapshot containing orderbook and derived metrics.
    """
    timestamp: str
    symbol: str
    mid_price: float
    spread: float
    spread_bps: float  # Spread in basis points

    # Volume metrics
    bid_volume: float  # Total volume on bid side
    ask_volume: float  # Total volume on ask side
    total_volume: float
    volume_imbalance: float  # (bid_vol - ask_vol) / total_vol

    # Depth metrics
    bid_levels: int  # Number of price levels with bids
    ask_levels: int  # Number of price levels with asks

    # Weighted metrics
    volume_weighted_bid: float  # Volume-weighted average bid price
    volume_weighted_ask: float  # Volume-weighted average ask price

    # Raw orderbook
    bids: List[List[float]]  # [[price, size], ...]
    asks: List[List[float]]  # [[price, size], ...]


def calculate_orderbook_metrics(
    bids: List[List[float]],
    asks: List[List[float]],
    symbol: str,
    timestamp: str,
    depth_levels: int = 20
) -> OrderflowSnapshot:
    """
    Calculate comprehensive orderflow metrics from orderbook snapshot.

    Args:
        bids: List of [price, size] for bid side
        asks: List of [price, size] for ask side
        symbol: Trading symbol
        timestamp: Timestamp of snapshot
        depth_levels: Number of price levels to consider

    Returns:
        OrderflowSnapshot with calculated metrics
    """
    # Limit to specified depth
    bids = bids[:depth_levels] if bids else []
    asks = asks[:depth_levels] if asks else []

    # Basic prices
    best_bid = bids[0][0] if bids else 0.0
    best_ask = asks[0][0] if asks else 0.0
    mid_price = (best_bid + best_ask) / 2 if (best_bid and best_ask) else 0.0
    spread = best_ask - best_bid if (best_bid and best_ask) else 0.0
    spread_bps = (spread / mid_price * 10000) if mid_price > 0 else 0.0

    # Volume calculations
    bid_volume = sum(size for _, size in bids)
    ask_volume = sum(size for _, size in asks)
    total_volume = bid_volume + ask_volume
    volume_imbalance = ((bid_volume - ask_volume) / total_volume) if total_volume > 0 else 0.0

    # Depth
    bid_levels = len(bids)
    ask_levels = len(asks)

    # Volume-weighted prices
    if bid_volume > 0:
        volume_weighted_bid = sum(price * size for price, size in bids) / bid_volume
    else:
        volume_weighted_bid = best_bid

    if ask_volume > 0:
        volume_weighted_ask = sum(price * size for price, size in asks) / ask_volume
    else:
        volume_weighted_ask = best_ask

    return OrderflowSnapshot(
        timestamp=timestamp,
        symbol=symbol,
        mid_price=mid_price,
        spread=spread,
        spread_bps=spread_bps,
        bid_volume=bid_volume,
        ask_volume=ask_volume,
        total_volume=total_volume,
        volume_imbalance=volume_imbalance,
        bid_levels=bid_levels,
        ask_levels=ask_levels,
        volume_weighted_bid=volume_weighted_bid,
        volume_weighted_ask=volume_weighted_ask,
        bids=bids,
        asks=asks
    )


def calculate_rolling_metrics(
    snapshots: List[OrderflowSnapshot],
    window: int = 20
) -> pl.DataFrame:
    """
    Calculate rolling statistics on orderflow metrics.

    Args:
        snapshots: List of OrderflowSnapshot objects
        window: Rolling window size

    Returns:
        Polars DataFrame with rolling metrics
    """
    # Convert to DataFrame
    data = {
        'timestamp': [s.timestamp for s in snapshots],
        'mid_price': [s.mid_price for s in snapshots],
        'spread_bps': [s.spread_bps for s in snapshots],
        'total_volume': [s.total_volume for s in snapshots],
        'volume_imbalance': [s.volume_imbalance for s in snapshots],
        'bid_volume': [s.bid_volume for s in snapshots],
        'ask_volume': [s.ask_volume for s in snapshots],
    }

    df = pl.DataFrame(data)

    # Calculate rolling statistics
    df = df.with_columns([
        # Volume metrics
        pl.col('total_volume').rolling_mean(window).alias('volume_ma'),
        pl.col('total_volume').rolling_std(window).alias('volume_std'),

        # Imbalance metrics
        pl.col('volume_imbalance').rolling_mean(window).alias('imbalance_ma'),
        pl.col('volume_imbalance').rolling_std(window).alias('imbalance_std'),

        # Spread metrics
        pl.col('spread_bps').rolling_mean(window).alias('spread_ma'),
        pl.col('spread_bps').rolling_std(window).alias('spread_std'),
    ])

    # Calculate z-scores (anomaly detection)
    df = df.with_columns([
        ((pl.col('total_volume') - pl.col('volume_ma')) / pl.col('volume_std')).alias('volume_zscore'),
        ((pl.col('volume_imbalance') - pl.col('imbalance_ma')) / pl.col('imbalance_std')).alias('imbalance_zscore'),
        ((pl.col('spread_bps') - pl.col('spread_ma')) / pl.col('spread_std')).alias('spread_zscore'),
    ])

    return df


def detect_volume_anomalies(
    df: pl.DataFrame,
    volume_threshold: float = 2.0,
    imbalance_threshold: float = 0.3
) -> pl.DataFrame:
    """
    Detect volume anomalies that may indicate breakouts.

    Args:
        df: DataFrame with rolling metrics
        volume_threshold: Z-score threshold for volume spike
        imbalance_threshold: Absolute imbalance threshold

    Returns:
        DataFrame with anomaly flags
    """
    df = df.with_columns([
        # Volume spike
        (pl.col('volume_zscore').abs() > volume_threshold).alias('volume_spike'),

        # Strong imbalance (buying or selling pressure)
        (pl.col('volume_imbalance').abs() > imbalance_threshold).alias('strong_imbalance'),

        # Buying pressure
        ((pl.col('volume_imbalance') > imbalance_threshold) &
         (pl.col('volume_zscore') > volume_threshold)).alias('buying_pressure'),

        # Selling pressure
        ((pl.col('volume_imbalance') < -imbalance_threshold) &
         (pl.col('volume_zscore') > volume_threshold)).alias('selling_pressure'),
    ])

    # Combined breakout signal
    df = df.with_columns([
        (pl.col('buying_pressure') | pl.col('selling_pressure')).alias('breakout_signal')
    ])

    return df


def calculate_orderflow_direction(
    df: pl.DataFrame,
    lookback: int = 5
) -> pl.DataFrame:
    """
    Calculate directional signal from orderflow.

    Args:
        df: DataFrame with orderflow metrics
        lookback: Number of periods to look back for trend

    Returns:
        DataFrame with directional signals
    """
    df = df.with_columns([
        # Price momentum
        (pl.col('mid_price').pct_change(lookback) * 100).alias('price_change_pct'),

        # Volume trend
        (pl.col('total_volume').rolling_mean(lookback) > pl.col('volume_ma')).alias('volume_increasing'),

        # Imbalance direction
        (pl.col('volume_imbalance') > 0).alias('bid_dominant'),
    ])

    # Generate signals
    df = df.with_columns([
        # Bullish: buying pressure + volume spike
        (pl.col('buying_pressure') & pl.col('volume_increasing')).alias('bullish_signal'),

        # Bearish: selling pressure + volume spike
        (pl.col('selling_pressure') & pl.col('volume_increasing')).alias('bearish_signal'),
    ])

    # Convert to position signals (-1, 0, 1)
    df = df.with_columns([
        pl.when(pl.col('bullish_signal')).then(pl.lit(1))
          .when(pl.col('bearish_signal')).then(pl.lit(-1))
          .otherwise(pl.lit(0))
          .alias('signal')
    ])

    return df


def calculate_liquidity_metrics(
    snapshots: List[OrderflowSnapshot],
    price_range_pct: float = 0.01  # 1% from mid price
) -> pl.DataFrame:
    """
    Calculate liquidity metrics within a price range.

    Args:
        snapshots: List of OrderflowSnapshot objects
        price_range_pct: Percentage range from mid price to consider

    Returns:
        DataFrame with liquidity metrics
    """
    liquidity_data = []

    for snapshot in snapshots:
        mid = snapshot.mid_price
        if mid == 0:
            continue

        price_range = mid * price_range_pct
        lower_bound = mid - price_range
        upper_bound = mid + price_range

        # Calculate liquidity within range
        bid_liquidity = sum(
            size for price, size in snapshot.bids
            if price >= lower_bound
        )

        ask_liquidity = sum(
            size for price, size in snapshot.asks
            if price <= upper_bound
        )

        total_liquidity = bid_liquidity + ask_liquidity

        liquidity_data.append({
            'timestamp': snapshot.timestamp,
            'mid_price': mid,
            'bid_liquidity': bid_liquidity,
            'ask_liquidity': ask_liquidity,
            'total_liquidity': total_liquidity,
            'liquidity_imbalance': (bid_liquidity - ask_liquidity) / total_liquidity if total_liquidity > 0 else 0,
        })

    return pl.DataFrame(liquidity_data)


def aggregate_orderflow_features(
    snapshots: List[OrderflowSnapshot],
    window: int = 20,
    volume_threshold: float = 2.0,
    imbalance_threshold: float = 0.3
) -> pl.DataFrame:
    """
    Calculate all orderflow features for backtesting.

    Args:
        snapshots: List of OrderflowSnapshot objects
        window: Rolling window for statistics
        volume_threshold: Z-score threshold for volume anomalies
        imbalance_threshold: Imbalance threshold for pressure detection

    Returns:
        DataFrame with all orderflow features and signals
    """
    # Calculate rolling metrics
    df = calculate_rolling_metrics(snapshots, window=window)

    # Detect anomalies
    df = detect_volume_anomalies(df, volume_threshold, imbalance_threshold)

    # Calculate directional signals
    df = calculate_orderflow_direction(df, lookback=window//4)

    return df
