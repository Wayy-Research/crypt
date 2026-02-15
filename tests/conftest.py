"""Shared fixtures for wrdex tests."""

import pytest
from datetime import datetime, timezone

from wrdex.models.schemas import PriceSnapshot
from wrdex.collectors.gas_oracle import GasOracle


@pytest.fixture
def gas_oracle() -> GasOracle:
    """GasOracle with known native token prices."""
    oracle = GasOracle(cache_ttl_seconds=60.0)
    oracle.update_native_prices({
        "ETH": 3000.0,
        "BNB": 600.0,
        "MATIC": 0.80,
        "SOL": 150.0,
    })
    return oracle


@pytest.fixture
def sample_snapshots() -> list[PriceSnapshot]:
    """Price snapshots with a clear arb opportunity."""
    now = datetime.now(timezone.utc)
    return [
        # WETH on Uniswap V3 - lower price (buy here)
        PriceSnapshot(
            timestamp=now,
            chain="ethereum",
            dex="uniswap_v3",
            pool_address="0xpool_uni",
            token_symbol="WETH",
            token_address="0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
            price_usd=3000.0,
            liquidity_usd=5_000_000.0,
            volume_24h=10_000_000.0,
            fee_tier=0.003,
        ),
        # WETH on SushiSwap - higher price (sell here)
        PriceSnapshot(
            timestamp=now,
            chain="ethereum",
            dex="sushiswap",
            pool_address="0xpool_sushi",
            token_symbol="WETH",
            token_address="0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
            price_usd=3030.0,  # 100 bps above uniswap
            liquidity_usd=2_000_000.0,
            volume_24h=5_000_000.0,
            fee_tier=0.003,
        ),
        # USDC on Uniswap - no arb (only 1 pool)
        PriceSnapshot(
            timestamp=now,
            chain="ethereum",
            dex="uniswap_v3",
            pool_address="0xpool_usdc",
            token_symbol="USDC",
            token_address="0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
            price_usd=1.0,
            liquidity_usd=10_000_000.0,
        ),
    ]


@pytest.fixture
def multi_dex_snapshots() -> list[PriceSnapshot]:
    """Snapshots across 3 DEXes with duplicate pools."""
    now = datetime.now(timezone.utc)
    return [
        PriceSnapshot(
            timestamp=now,
            chain="arbitrum",
            dex="uniswap_v3",
            pool_address="0xarb_uni1",
            token_symbol="WETH",
            token_address="0x82aF49447D8a07e3bd95BD0d56f35241523fBab1",
            price_usd=3000.0,
            liquidity_usd=3_000_000.0,
        ),
        # Duplicate uniswap pool with lower liquidity (should be filtered)
        PriceSnapshot(
            timestamp=now,
            chain="arbitrum",
            dex="uniswap_v3",
            pool_address="0xarb_uni2",
            token_symbol="WETH",
            token_address="0x82aF49447D8a07e3bd95BD0d56f35241523fBab1",
            price_usd=2999.0,
            liquidity_usd=500_000.0,
        ),
        PriceSnapshot(
            timestamp=now,
            chain="arbitrum",
            dex="camelot",
            pool_address="0xarb_cam",
            token_symbol="WETH",
            token_address="0x82aF49447D8a07e3bd95BD0d56f35241523fBab1",
            price_usd=3015.0,
            liquidity_usd=1_000_000.0,
        ),
        PriceSnapshot(
            timestamp=now,
            chain="arbitrum",
            dex="sushiswap",
            pool_address="0xarb_sushi",
            token_symbol="WETH",
            token_address="0x82aF49447D8a07e3bd95BD0d56f35241523fBab1",
            price_usd=3020.0,
            liquidity_usd=2_000_000.0,
        ),
    ]
