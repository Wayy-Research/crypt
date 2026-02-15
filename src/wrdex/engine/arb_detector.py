"""
Arbitrage Detector - core spread computation engine.

Finds cross-DEX arbitrage opportunities by comparing prices
for the same token across different DEXes on the same chain.
"""

from typing import List, Dict, Tuple, Optional
from datetime import datetime

import numpy as np

from wrdex.models.schemas import PriceSnapshot
from wrdex.collectors.gas_oracle import GasOracle
from wrdex.config import DEX_FEES, settings


class ArbOpportunity:
    """Detected arbitrage opportunity."""

    __slots__ = [
        "token_symbol", "chain",
        "buy_dex", "buy_pool", "buy_price", "buy_liquidity",
        "sell_dex", "sell_pool", "sell_price", "sell_liquidity",
        "spread_bps", "spread_pct",
        "gas_cost_usd", "fee_cost_usd", "slippage_usd",
        "net_profit_usd", "optimal_trade_size",
        "detected_at",
    ]

    def __init__(
        self,
        token_symbol: str,
        chain: str,
        buy_dex: str,
        buy_pool: str,
        buy_price: float,
        buy_liquidity: float,
        sell_dex: str,
        sell_pool: str,
        sell_price: float,
        sell_liquidity: float,
        spread_bps: int,
        spread_pct: float,
        gas_cost_usd: float = 0.0,
        fee_cost_usd: float = 0.0,
        slippage_usd: float = 0.0,
        net_profit_usd: float = 0.0,
        optimal_trade_size: float = 0.0,
    ):
        self.token_symbol = token_symbol
        self.chain = chain
        self.buy_dex = buy_dex
        self.buy_pool = buy_pool
        self.buy_price = buy_price
        self.buy_liquidity = buy_liquidity
        self.sell_dex = sell_dex
        self.sell_pool = sell_pool
        self.sell_price = sell_price
        self.sell_liquidity = sell_liquidity
        self.spread_bps = spread_bps
        self.spread_pct = spread_pct
        self.gas_cost_usd = gas_cost_usd
        self.fee_cost_usd = fee_cost_usd
        self.slippage_usd = slippage_usd
        self.net_profit_usd = net_profit_usd
        self.optimal_trade_size = optimal_trade_size
        self.detected_at = datetime.utcnow()

    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "token_symbol": self.token_symbol,
            "chain": self.chain,
            "buy_dex": self.buy_dex,
            "buy_pool": self.buy_pool,
            "buy_price": self.buy_price,
            "buy_liquidity": self.buy_liquidity,
            "sell_dex": self.sell_dex,
            "sell_pool": self.sell_pool,
            "sell_price": self.sell_price,
            "sell_liquidity": self.sell_liquidity,
            "spread_bps": self.spread_bps,
            "spread_pct": round(self.spread_pct, 4),
            "gas_cost_usd": round(self.gas_cost_usd, 4),
            "fee_cost_usd": round(self.fee_cost_usd, 4),
            "slippage_usd": round(self.slippage_usd, 4),
            "net_profit_usd": round(self.net_profit_usd, 4),
            "optimal_trade_size": round(self.optimal_trade_size, 2),
            "detected_at": self.detected_at.isoformat(),
        }


class ArbDetector:
    """
    Cross-DEX arbitrage detector.

    For each token, compares all pairwise prices across DEXes
    on the same chain. Computes gas-adjusted net profit.
    """

    def __init__(
        self,
        gas_oracle: GasOracle,
        min_spread_bps: int = 10,
        default_trade_size: float = 1000.0,
    ):
        self.gas_oracle = gas_oracle
        self.min_spread_bps = min_spread_bps
        self.default_trade_size = default_trade_size

    def scan(
        self,
        snapshots: List[PriceSnapshot],
    ) -> List[ArbOpportunity]:
        """
        Scan price snapshots for arbitrage opportunities.

        Groups snapshots by (chain, token), then computes pairwise
        spreads across DEXes.

        Args:
            snapshots: Fresh price snapshots from poller

        Returns:
            List of ArbOpportunity sorted by net_profit descending
        """
        # Group by chain + token
        groups: Dict[str, List[PriceSnapshot]] = {}
        for snap in snapshots:
            key = f"{snap.chain}:{snap.token_symbol}"
            if key not in groups:
                groups[key] = []
            groups[key].append(snap)

        opportunities: List[ArbOpportunity] = []

        for key, group in groups.items():
            if len(group) < 2:
                continue  # Need at least 2 DEXes to compare

            # Deduplicate by DEX (keep highest liquidity pool per DEX)
            dex_best: Dict[str, PriceSnapshot] = {}
            for snap in group:
                if snap.dex not in dex_best or snap.liquidity_usd > dex_best[snap.dex].liquidity_usd:
                    dex_best[snap.dex] = snap

            dex_snaps = list(dex_best.values())
            if len(dex_snaps) < 2:
                continue

            # Pairwise comparison
            chain = dex_snaps[0].chain
            token = dex_snaps[0].token_symbol

            for i in range(len(dex_snaps)):
                for j in range(i + 1, len(dex_snaps)):
                    a = dex_snaps[i]
                    b = dex_snaps[j]

                    # Determine buy/sell
                    if a.price_usd < b.price_usd:
                        buy, sell = a, b
                    else:
                        buy, sell = b, a

                    if buy.price_usd <= 0:
                        continue

                    # Calculate spread
                    spread_pct = (sell.price_usd - buy.price_usd) / buy.price_usd
                    spread_bps = int(spread_pct * 10000)

                    if spread_bps < self.min_spread_bps:
                        continue

                    # Calculate costs
                    gas_cost = self._calculate_gas_cost(chain, buy.dex, sell.dex)
                    fee_cost = self._calculate_fee_cost(
                        buy.dex, sell.dex, self.default_trade_size
                    )
                    slippage = self._estimate_slippage(
                        self.default_trade_size,
                        min(buy.liquidity_usd, sell.liquidity_usd),
                    )

                    # Net profit for default trade size
                    gross_profit = spread_pct * self.default_trade_size
                    net_profit = gross_profit - gas_cost - fee_cost - slippage

                    # Optimal trade size (rough heuristic)
                    min_liq = min(buy.liquidity_usd, sell.liquidity_usd)
                    optimal_size = min(min_liq * 0.01, self.default_trade_size * 10)

                    opp = ArbOpportunity(
                        token_symbol=token,
                        chain=chain,
                        buy_dex=buy.dex,
                        buy_pool=buy.pool_address,
                        buy_price=buy.price_usd,
                        buy_liquidity=buy.liquidity_usd,
                        sell_dex=sell.dex,
                        sell_pool=sell.pool_address,
                        sell_price=sell.price_usd,
                        sell_liquidity=sell.liquidity_usd,
                        spread_bps=spread_bps,
                        spread_pct=spread_pct,
                        gas_cost_usd=gas_cost,
                        fee_cost_usd=fee_cost,
                        slippage_usd=slippage,
                        net_profit_usd=net_profit,
                        optimal_trade_size=optimal_size,
                    )
                    opportunities.append(opp)

        # Sort by net profit descending
        opportunities.sort(key=lambda o: o.net_profit_usd, reverse=True)
        return opportunities

    def _calculate_gas_cost(self, chain: str, buy_dex: str, sell_dex: str) -> float:
        """Calculate total gas cost for buy + sell swaps."""
        buy_gas = self.gas_oracle.get_swap_cost_usd(chain, buy_dex)
        sell_gas = self.gas_oracle.get_swap_cost_usd(chain, sell_dex)
        return buy_gas + sell_gas

    def _calculate_fee_cost(
        self, buy_dex: str, sell_dex: str, trade_size: float
    ) -> float:
        """Calculate DEX fee cost for buy + sell."""
        buy_fee_rate = DEX_FEES.get(buy_dex, 0.003)
        sell_fee_rate = DEX_FEES.get(sell_dex, 0.003)
        return trade_size * (buy_fee_rate + sell_fee_rate)

    def _estimate_slippage(
        self, trade_size: float, pool_liquidity: float
    ) -> float:
        """
        Estimate slippage using constant-product AMM approximation.

        slippage ~= trade_size / (2 * liquidity)
        """
        if pool_liquidity <= 0:
            return trade_size * 0.01  # 1% default
        return trade_size * trade_size / (2 * pool_liquidity)
