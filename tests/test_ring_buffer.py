"""Tests for wrdex ring buffer storage."""

import pytest
from datetime import datetime, timezone

import polars as pl

from wrdex.storage.ring_buffer import RingBuffer
from wrdex.models.schemas import PriceSnapshot


def _make_snapshot(
    token: str = "WETH",
    dex: str = "uniswap_v3",
    price: float = 3000.0,
    chain: str = "ethereum",
    liquidity: float = 1_000_000.0,
) -> PriceSnapshot:
    return PriceSnapshot(
        timestamp=datetime.now(timezone.utc),
        chain=chain,
        dex=dex,
        pool_address=f"0x{dex}_{token}",
        token_symbol=token,
        token_address=f"0xaddr_{token}",
        price_usd=price,
        liquidity_usd=liquidity,
    )


class TestRingBuffer:
    """Tests for RingBuffer."""

    def test_empty_buffer(self):
        buf = RingBuffer(max_size=100)
        assert len(buf) == 0
        df = buf.to_dataframe()
        assert df.is_empty()

    def test_append_and_length(self):
        buf = RingBuffer(max_size=100)
        snaps = [_make_snapshot(), _make_snapshot(dex="sushiswap")]
        buf.append(snaps)
        assert len(buf) == 2

    def test_to_dataframe_schema(self):
        buf = RingBuffer(max_size=100)
        buf.append([_make_snapshot()])
        df = buf.to_dataframe()

        assert not df.is_empty()
        assert "token_symbol" in df.columns
        assert "price_usd" in df.columns
        assert "dex" in df.columns
        assert "chain" in df.columns
        assert "liquidity_usd" in df.columns

    def test_max_size_eviction(self):
        buf = RingBuffer(max_size=5)
        for i in range(10):
            buf.append([_make_snapshot(price=float(i))])
        assert len(buf) == 5

        # Should contain the last 5 entries (prices 5-9)
        df = buf.to_dataframe()
        prices = df["price_usd"].to_list()
        assert prices == [5.0, 6.0, 7.0, 8.0, 9.0]

    def test_get_spread_history_single_dex(self):
        """Single DEX means spread_bps should be 0."""
        buf = RingBuffer(max_size=100)
        buf.append([_make_snapshot(token="WETH", dex="uniswap_v3", price=3000.0)])
        result = buf.get_spread_history("WETH")

        assert not result.is_empty()
        assert result["spread_bps"][0] == 0

    def test_get_spread_history_multiple_dex(self):
        """Multiple DEXes with different prices should show spread."""
        buf = RingBuffer(max_size=100)
        now = datetime.now(timezone.utc)

        # Same timestamp, different DEXes
        snaps = [
            PriceSnapshot(
                timestamp=now, chain="ethereum", dex="uniswap_v3",
                pool_address="0x1", token_symbol="WETH",
                token_address="0xaddr", price_usd=3000.0,
                liquidity_usd=1_000_000.0,
            ),
            PriceSnapshot(
                timestamp=now, chain="ethereum", dex="sushiswap",
                pool_address="0x2", token_symbol="WETH",
                token_address="0xaddr", price_usd=3030.0,
                liquidity_usd=1_000_000.0,
            ),
        ]
        buf.append(snaps)
        result = buf.get_spread_history("WETH")

        assert not result.is_empty()
        # Spread = (3030-3000)/3000 * 10000 = 100 bps
        assert result["spread_bps"][0] == 100

    def test_get_spread_history_unknown_token(self):
        buf = RingBuffer(max_size=100)
        buf.append([_make_snapshot(token="WETH")])
        result = buf.get_spread_history("UNKNOWN_TOKEN")
        assert result.is_empty()

    def test_get_latest_by_token(self):
        buf = RingBuffer(max_size=100)
        buf.append([
            _make_snapshot(token="WETH", price=3000.0),
            _make_snapshot(token="USDC", price=1.0),
            _make_snapshot(token="WETH", dex="sushiswap", price=3010.0),
        ])
        grouped = buf.get_latest_by_token()

        assert "WETH" in grouped
        assert "USDC" in grouped
        assert len(grouped["WETH"]) == 2
        assert len(grouped["USDC"]) == 1
