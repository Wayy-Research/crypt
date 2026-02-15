"""Tests for wrdex gas oracle."""

import time
import pytest

from wrdex.collectors.gas_oracle import GasOracle
from wrdex.config import CHAIN_CONFIG, SWAP_GAS_UNITS


class TestGasOracle:
    """Tests for GasOracle."""

    def test_default_gas_prices(self):
        oracle = GasOracle()
        # Should have defaults for known chains
        assert oracle._get_default_gas("ethereum") == 30.0
        assert oracle._get_default_gas("arbitrum") == 0.1
        assert oracle._get_default_gas("base") == 0.01
        assert oracle._get_default_gas("bsc") == 3.0
        assert oracle._get_default_gas("polygon") == 30.0
        # Unknown chain defaults to 30
        assert oracle._get_default_gas("unknown_chain") == 30.0

    def test_swap_cost_with_native_prices(self):
        oracle = GasOracle()
        oracle.update_native_prices({"ETH": 3000.0})

        cost = oracle.get_swap_cost_usd("ethereum", "uniswap_v3")
        # 30 gwei * 150000 units * $3000 / 1e9 = $13.50
        assert abs(cost - 13.50) < 0.01

    def test_swap_cost_zero_native_price(self):
        """Should return 0 if native token price is unknown."""
        oracle = GasOracle()
        cost = oracle.get_swap_cost_usd("ethereum", "uniswap_v3")
        assert cost == 0.0

    def test_swap_cost_different_dexes(self):
        oracle = GasOracle()
        oracle.update_native_prices({"ETH": 3000.0})

        uni_cost = oracle.get_swap_cost_usd("ethereum", "uniswap_v3")
        curve_cost = oracle.get_swap_cost_usd("ethereum", "curve")

        # Curve uses 300k gas units vs Uniswap's 150k
        assert curve_cost > uni_cost
        assert abs(curve_cost / uni_cost - 2.0) < 0.01

    def test_swap_cost_cheap_chains(self):
        oracle = GasOracle()
        oracle.update_native_prices({"ETH": 3000.0, "BNB": 600.0})

        eth_cost = oracle.get_swap_cost_usd("ethereum", "uniswap_v3")
        arb_cost = oracle.get_swap_cost_usd("arbitrum", "uniswap_v3")

        # Arbitrum gas should be much cheaper (0.1 gwei vs 30)
        assert arb_cost < eth_cost
        assert arb_cost < 1.0  # Should be sub-dollar

    def test_cache_respects_ttl(self):
        oracle = GasOracle(cache_ttl_seconds=0.1)
        oracle.update_native_prices({"ETH": 3000.0})

        # Manually set cache
        oracle._cache["ethereum"] = {
            "gas_gwei": 50.0,
            "native_usd": 3000.0,
            "updated_at": time.time(),
        }

        # Should use cached value
        cost = oracle.get_swap_cost_usd("ethereum", "uniswap_v3")
        expected_cached = 50.0 * 150000 * 3000.0 / 1e9
        assert abs(cost - expected_cached) < 0.01

        # Wait for TTL to expire
        time.sleep(0.15)

        # Should fall back to default gas (30 gwei)
        cost_after = oracle.get_swap_cost_usd("ethereum", "uniswap_v3")
        expected_default = 30.0 * 150000 * 3000.0 / 1e9
        assert abs(cost_after - expected_default) < 0.01

    def test_get_all_gas_costs(self):
        oracle = GasOracle()
        oracle.update_native_prices({"ETH": 3000.0, "BNB": 600.0, "MATIC": 0.80, "SOL": 150.0})

        costs = oracle.get_all_gas_costs()

        # Should have entries for all chains in CHAIN_CONFIG
        for chain in CHAIN_CONFIG:
            assert chain in costs

        # All costs should be non-negative
        for chain, cost in costs.items():
            assert cost >= 0.0

    def test_update_native_prices(self):
        oracle = GasOracle()
        assert oracle._native_prices["ETH"] == 0.0

        oracle.update_native_prices({"ETH": 4000.0})
        assert oracle._native_prices["ETH"] == 4000.0

        # Partial update should not clobber other prices
        oracle.update_native_prices({"BNB": 700.0})
        assert oracle._native_prices["ETH"] == 4000.0
        assert oracle._native_prices["BNB"] == 700.0

    def test_parse_gas_response_ethereum(self):
        oracle = GasOracle()
        data = {"result": {"ProposeGasPrice": "25"}}
        assert oracle._parse_gas_response("ethereum", data) == 25.0

    def test_parse_gas_response_bsc(self):
        oracle = GasOracle()
        data = {"result": {"ProposeGasPrice": "5"}}
        assert oracle._parse_gas_response("bsc", data) == 5.0
