"""Tests for wrdex Pydantic schemas."""

import pytest
from datetime import datetime, timezone

from wrdex.models.schemas import PriceSnapshot, ScanResult, DashboardState


class TestPriceSnapshot:
    """Tests for PriceSnapshot model."""

    def test_create_minimal(self):
        snap = PriceSnapshot(
            timestamp=datetime.now(timezone.utc),
            chain="ethereum",
            dex="uniswap_v3",
            pool_address="0x1234",
            token_symbol="WETH",
            token_address="0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
            price_usd=3000.0,
        )
        assert snap.chain == "ethereum"
        assert snap.liquidity_usd == 0.0  # default
        assert snap.fee_tier == 0.003  # default
        assert snap.source == "dexscreener"  # default

    def test_model_dump_json(self):
        snap = PriceSnapshot(
            timestamp=datetime.now(timezone.utc),
            chain="ethereum",
            dex="uniswap_v3",
            pool_address="0x1234",
            token_symbol="WETH",
            token_address="0xaddr",
            price_usd=3000.0,
            liquidity_usd=5_000_000.0,
        )
        d = snap.model_dump(mode="json")
        assert isinstance(d["timestamp"], str)
        assert d["price_usd"] == 3000.0


class TestScanResult:
    """Tests for ScanResult model."""

    def test_create(self):
        result = ScanResult(
            timestamp=datetime.now(timezone.utc),
            cycle_duration_ms=150.5,
            tokens_scanned=10,
            pools_checked=45,
            opportunities_found=3,
            top_opportunity_bps=50,
        )
        assert result.tokens_scanned == 10
        assert result.errors == []  # default

    def test_with_errors(self):
        result = ScanResult(
            timestamp=datetime.now(timezone.utc),
            cycle_duration_ms=200.0,
            tokens_scanned=5,
            pools_checked=10,
            opportunities_found=0,
            errors=["DexScreener timeout", "GeckoTerminal 429"],
        )
        assert len(result.errors) == 2


class TestDashboardState:
    """Tests for DashboardState model."""

    def test_create_with_defaults(self):
        state = DashboardState(
            last_updated=datetime.now(timezone.utc),
            active_chains=["ethereum", "arbitrum"],
            tokens_tracked=10,
            pools_tracked=50,
        )
        assert state.scan_cycle_ms == 0.0
        assert state.opportunities == []
        assert state.price_matrix == {}
        assert state.gas_prices == {}

    def test_create_full(self):
        state = DashboardState(
            last_updated=datetime.now(timezone.utc),
            active_chains=["ethereum"],
            tokens_tracked=5,
            pools_tracked=20,
            scan_cycle_ms=100.0,
            opportunities=[{"token": "WETH", "spread_bps": 50}],
            price_matrix={"WETH": {"uniswap_v3": 3000.0, "sushiswap": 3015.0}},
            gas_prices={"ethereum": 13.5, "arbitrum": 0.045},
        )
        assert len(state.opportunities) == 1
        assert state.price_matrix["WETH"]["uniswap_v3"] == 3000.0
