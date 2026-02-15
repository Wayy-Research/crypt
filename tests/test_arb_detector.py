"""Tests for wrdex arb detection engine."""

import pytest
from datetime import datetime, timezone

from wrdex.engine.arb_detector import ArbDetector, ArbOpportunity
from wrdex.collectors.gas_oracle import GasOracle
from wrdex.models.schemas import PriceSnapshot
from wrdex.config import DEX_FEES


class TestArbOpportunity:
    """Tests for ArbOpportunity data class."""

    def test_to_dict_contains_all_fields(self):
        opp = ArbOpportunity(
            token_symbol="WETH",
            chain="ethereum",
            buy_dex="uniswap_v3",
            buy_pool="0xbuy",
            buy_price=3000.0,
            buy_liquidity=5_000_000.0,
            sell_dex="sushiswap",
            sell_pool="0xsell",
            sell_price=3030.0,
            sell_liquidity=2_000_000.0,
            spread_bps=100,
            spread_pct=0.01,
            gas_cost_usd=5.0,
            fee_cost_usd=6.0,
            slippage_usd=0.25,
            net_profit_usd=1.25,
            optimal_trade_size=20000.0,
        )
        d = opp.to_dict()

        assert d["token_symbol"] == "WETH"
        assert d["chain"] == "ethereum"
        assert d["buy_dex"] == "uniswap_v3"
        assert d["sell_dex"] == "sushiswap"
        assert d["spread_bps"] == 100
        assert d["net_profit_usd"] == 1.25
        assert "detected_at" in d

    def test_slots_prevent_arbitrary_attributes(self):
        opp = ArbOpportunity(
            token_symbol="WETH",
            chain="ethereum",
            buy_dex="uni",
            buy_pool="0x1",
            buy_price=100.0,
            buy_liquidity=1000.0,
            sell_dex="sushi",
            sell_pool="0x2",
            sell_price=101.0,
            sell_liquidity=1000.0,
            spread_bps=100,
            spread_pct=0.01,
        )
        with pytest.raises(AttributeError):
            opp.random_field = "should fail"


class TestArbDetector:
    """Tests for ArbDetector.scan()."""

    def test_detects_basic_opportunity(self, gas_oracle, sample_snapshots):
        detector = ArbDetector(
            gas_oracle=gas_oracle,
            min_spread_bps=10,
            default_trade_size=1000.0,
        )
        opps = detector.scan(sample_snapshots)

        assert len(opps) == 1
        opp = opps[0]
        assert opp.token_symbol == "WETH"
        assert opp.buy_dex == "uniswap_v3"
        assert opp.sell_dex == "sushiswap"
        assert opp.buy_price == 3000.0
        assert opp.sell_price == 3030.0

    def test_spread_calculation(self, gas_oracle, sample_snapshots):
        detector = ArbDetector(
            gas_oracle=gas_oracle,
            min_spread_bps=10,
            default_trade_size=1000.0,
        )
        opps = detector.scan(sample_snapshots)

        opp = opps[0]
        expected_spread_pct = (3030.0 - 3000.0) / 3000.0
        expected_spread_bps = int(expected_spread_pct * 10000)  # 100 bps

        assert opp.spread_bps == expected_spread_bps
        assert abs(opp.spread_pct - expected_spread_pct) < 1e-6

    def test_filters_below_min_spread(self, gas_oracle, sample_snapshots):
        detector = ArbDetector(
            gas_oracle=gas_oracle,
            min_spread_bps=200,  # 2% minimum - above our 1% spread
            default_trade_size=1000.0,
        )
        opps = detector.scan(sample_snapshots)
        assert len(opps) == 0

    def test_ignores_single_dex_tokens(self, gas_oracle, sample_snapshots):
        """USDC only has 1 pool, should produce no opportunities."""
        detector = ArbDetector(
            gas_oracle=gas_oracle,
            min_spread_bps=1,
        )
        opps = detector.scan(sample_snapshots)

        # Only WETH should have an opportunity, not USDC
        symbols = {o.token_symbol for o in opps}
        assert "USDC" not in symbols

    def test_deduplicates_by_dex(self, gas_oracle, multi_dex_snapshots):
        """Should keep highest-liquidity pool per DEX."""
        detector = ArbDetector(
            gas_oracle=gas_oracle,
            min_spread_bps=1,
            default_trade_size=1000.0,
        )
        opps = detector.scan(multi_dex_snapshots)

        # Should have pairwise from 3 unique DEXes: C(3,2) = 3 pairs max
        assert len(opps) <= 3

        # The duplicate uniswap pool (lower liquidity) should not appear
        buy_pools = {o.buy_pool for o in opps}
        sell_pools = {o.sell_pool for o in opps}
        all_pools = buy_pools | sell_pools
        assert "0xarb_uni2" not in all_pools  # Low-liquidity dupe filtered out

    def test_gas_cost_calculation(self, gas_oracle):
        """Gas cost = gas_gwei * gas_units * native_price / 1e9 for both swaps."""
        detector = ArbDetector(
            gas_oracle=gas_oracle,
            min_spread_bps=1,
        )
        cost = detector._calculate_gas_cost("ethereum", "uniswap_v3", "sushiswap")

        # ETH at $3000, default gas 30 gwei
        # uniswap: 30 * 150000 * 3000 / 1e9 = 13.5
        # sushiswap: 30 * 120000 * 3000 / 1e9 = 10.8
        expected = 13.5 + 10.8
        assert abs(cost - expected) < 0.01

    def test_fee_cost_calculation(self, gas_oracle):
        detector = ArbDetector(gas_oracle=gas_oracle, min_spread_bps=1)
        trade_size = 1000.0
        cost = detector._calculate_fee_cost("uniswap_v3", "sushiswap", trade_size)

        # Default fee for unknown dex keys: 0.003 each
        expected = trade_size * (0.003 + 0.003)
        assert abs(cost - expected) < 0.01

    def test_slippage_estimation(self, gas_oracle):
        detector = ArbDetector(gas_oracle=gas_oracle, min_spread_bps=1)

        # Normal case: trade_size^2 / (2 * liquidity)
        slippage = detector._estimate_slippage(1000.0, 1_000_000.0)
        expected = 1000.0 * 1000.0 / (2 * 1_000_000.0)  # 0.5
        assert abs(slippage - expected) < 1e-6

    def test_slippage_zero_liquidity(self, gas_oracle):
        """Zero liquidity should default to 1% of trade size."""
        detector = ArbDetector(gas_oracle=gas_oracle, min_spread_bps=1)
        slippage = detector._estimate_slippage(1000.0, 0.0)
        assert slippage == 10.0  # 1% of $1000

    def test_net_profit_calculation(self, gas_oracle, sample_snapshots):
        """net = spread_pct * trade_size - gas - fees - slippage."""
        trade_size = 1000.0
        detector = ArbDetector(
            gas_oracle=gas_oracle,
            min_spread_bps=1,
            default_trade_size=trade_size,
        )
        opps = detector.scan(sample_snapshots)
        opp = opps[0]

        # Manually compute expected
        spread_pct = (3030.0 - 3000.0) / 3000.0
        gross = spread_pct * trade_size
        gas = detector._calculate_gas_cost("ethereum", "uniswap_v3", "sushiswap")
        fees = detector._calculate_fee_cost("uniswap_v3", "sushiswap", trade_size)
        slippage = detector._estimate_slippage(trade_size, min(5_000_000.0, 2_000_000.0))
        expected_net = gross - gas - fees - slippage

        assert abs(opp.net_profit_usd - expected_net) < 0.01

    def test_sorted_by_net_profit(self, gas_oracle, multi_dex_snapshots):
        detector = ArbDetector(
            gas_oracle=gas_oracle,
            min_spread_bps=1,
            default_trade_size=1000.0,
        )
        opps = detector.scan(multi_dex_snapshots)

        if len(opps) > 1:
            for i in range(len(opps) - 1):
                assert opps[i].net_profit_usd >= opps[i + 1].net_profit_usd

    def test_empty_snapshots(self, gas_oracle):
        detector = ArbDetector(gas_oracle=gas_oracle, min_spread_bps=1)
        opps = detector.scan([])
        assert opps == []

    def test_zero_price_ignored(self, gas_oracle):
        """Snapshots with price_usd=0 should not produce opportunities."""
        now = datetime.now(timezone.utc)
        snapshots = [
            PriceSnapshot(
                timestamp=now, chain="ethereum", dex="uni",
                pool_address="0x1", token_symbol="WETH",
                token_address="0xaddr", price_usd=0.0,
                liquidity_usd=1_000_000.0,
            ),
            PriceSnapshot(
                timestamp=now, chain="ethereum", dex="sushi",
                pool_address="0x2", token_symbol="WETH",
                token_address="0xaddr", price_usd=3000.0,
                liquidity_usd=1_000_000.0,
            ),
        ]
        detector = ArbDetector(gas_oracle=gas_oracle, min_spread_bps=1)
        opps = detector.scan(snapshots)
        assert len(opps) == 0
