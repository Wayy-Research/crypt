"""
Gas Oracle - fetches current gas prices per chain.

Provides gas cost estimates for swap transactions.
"""

import time
from typing import Dict, Optional
from datetime import datetime

import httpx

from wrdex.config import CHAIN_CONFIG, SWAP_GAS_UNITS


class GasOracle:
    """
    Fetches and caches gas prices per chain.

    Gas is the key factor in arb profitability:
    net_profit = spread - gas_cost - slippage - fees
    """

    def __init__(self, cache_ttl_seconds: float = 15.0):
        self.cache_ttl = cache_ttl_seconds
        self._cache: Dict[str, Dict] = {}  # chain -> {gas_gwei, native_usd, updated_at}
        self._native_prices: Dict[str, float] = {
            "ETH": 0.0,
            "BNB": 0.0,
            "MATIC": 0.0,
            "SOL": 0.0,
        }

    def update_native_prices(self, prices: Dict[str, float]) -> None:
        """Update native token prices from price poller."""
        self._native_prices.update(prices)

    def get_swap_cost_usd(self, chain: str, dex: str = "uniswap_v3") -> float:
        """
        Get estimated swap cost in USD for a chain.

        Args:
            chain: Chain name
            dex: DEX name (for gas unit lookup)

        Returns:
            Estimated swap cost in USD
        """
        cached = self._cache.get(chain)
        if cached and (time.time() - cached["updated_at"]) < self.cache_ttl:
            gas_gwei = cached["gas_gwei"]
            native_usd = cached["native_usd"]
        else:
            # Use defaults if cache is stale
            gas_gwei = self._get_default_gas(chain)
            native_token = CHAIN_CONFIG.get(chain, {}).get("native_token", "ETH")
            native_usd = self._native_prices.get(native_token, 0.0)

        gas_units = SWAP_GAS_UNITS.get(dex, 150000)

        # cost = gas_gwei * gas_units * native_price / 1e9
        if native_usd > 0 and gas_gwei > 0:
            return gas_gwei * gas_units * native_usd / 1e9
        return 0.0

    def _get_default_gas(self, chain: str) -> float:
        """Get default gas price in gwei for a chain."""
        defaults = {
            "ethereum": 30.0,
            "arbitrum": 0.1,
            "base": 0.01,
            "bsc": 3.0,
            "polygon": 30.0,
            "solana": 0.000005,  # SOL lamports per signature
        }
        return defaults.get(chain, 30.0)

    async def refresh(self, client: httpx.AsyncClient) -> None:
        """Refresh gas prices for all chains."""
        for chain, config in CHAIN_CONFIG.items():
            try:
                gas_api = config.get("gas_api", "")
                if not gas_api:
                    continue

                response = await client.get(gas_api, timeout=10.0)
                if response.status_code == 200:
                    data = response.json()
                    gas_gwei = self._parse_gas_response(chain, data)
                    native_token = config.get("native_token", "ETH")

                    self._cache[chain] = {
                        "gas_gwei": gas_gwei,
                        "native_usd": self._native_prices.get(native_token, 0.0),
                        "updated_at": time.time(),
                    }
            except Exception as e:
                # Use defaults on failure
                pass

    def _parse_gas_response(self, chain: str, data: Dict) -> float:
        """Parse gas price from API response."""
        if chain == "ethereum":
            result = data.get("result", {})
            return float(result.get("ProposeGasPrice", 30))
        elif chain in ("arbitrum", "base", "polygon"):
            result = data.get("result", "0x0")
            if isinstance(result, str) and result.startswith("0x"):
                return int(result, 16) / 1e9  # wei to gwei
            return 0.1
        elif chain == "bsc":
            result = data.get("result", {})
            return float(result.get("ProposeGasPrice", 3))
        return 30.0

    def get_all_gas_costs(self) -> Dict[str, float]:
        """Get swap cost for all chains."""
        return {
            chain: self.get_swap_cost_usd(chain)
            for chain in CHAIN_CONFIG
        }
