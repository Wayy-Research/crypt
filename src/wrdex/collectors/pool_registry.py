"""
Pool Registry - discovers and caches DEX pool addresses for tracked tokens.

Uses DexScreener and GeckoTerminal to find the best pools per token per DEX.
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field

from wrdata.providers.dexscreener_provider import DexScreenerProvider
from wrdata.providers.geckoterminal_provider import GeckoTerminalProvider
from wrdex.config import WATCHED_TOKENS, CHAIN_CONFIG


@dataclass
class PoolInfo:
    """Cached pool information."""
    chain: str
    dex: str
    pool_address: str
    token_symbol: str
    token_address: str
    quote_token: str
    fee_tier: float
    liquidity_usd: float
    volume_24h: float
    last_updated: datetime = field(default_factory=datetime.utcnow)


class PoolRegistry:
    """
    Discovers and caches pool addresses for tracked tokens across DEXes.

    Refreshes pool data every `refresh_interval` minutes to pick up
    new pools and updated liquidity.
    """

    def __init__(
        self,
        refresh_interval_minutes: int = 5,
        min_liquidity_usd: float = 10000.0,
    ):
        self.refresh_interval = timedelta(minutes=refresh_interval_minutes)
        self.min_liquidity = min_liquidity_usd
        self._dexscreener = DexScreenerProvider()
        self._geckoterminal = GeckoTerminalProvider()
        self._pools: Dict[str, Dict[str, List[PoolInfo]]] = {}  # chain -> token -> pools
        self._last_refresh: Optional[datetime] = None

    def needs_refresh(self) -> bool:
        """Check if pool data needs refreshing."""
        if self._last_refresh is None:
            return True
        return datetime.utcnow() - self._last_refresh > self.refresh_interval

    def refresh(self, chains: Optional[List[str]] = None) -> int:
        """
        Refresh pool data for all tracked tokens.

        Args:
            chains: Chains to refresh (default: all configured chains)

        Returns:
            Total number of pools discovered
        """
        chains = chains or list(WATCHED_TOKENS.keys())
        total_pools = 0

        for chain in chains:
            if chain not in WATCHED_TOKENS:
                continue

            chain_config = CHAIN_CONFIG.get(chain, {})
            dexscreener_chain = chain_config.get("dexscreener_id", chain)

            if chain not in self._pools:
                self._pools[chain] = {}

            for token_symbol, token_address in WATCHED_TOKENS[chain].items():
                pools = self._discover_pools(
                    chain=chain,
                    dexscreener_chain=dexscreener_chain,
                    token_symbol=token_symbol,
                    token_address=token_address,
                )
                self._pools[chain][token_symbol] = pools
                total_pools += len(pools)

        self._last_refresh = datetime.utcnow()
        return total_pools

    def _discover_pools(
        self,
        chain: str,
        dexscreener_chain: str,
        token_symbol: str,
        token_address: str,
    ) -> List[PoolInfo]:
        """Discover pools for a token using DexScreener."""
        pools: List[PoolInfo] = []

        try:
            result = self._dexscreener.get_token_pairs(
                chain_id=dexscreener_chain,
                token_address=token_address,
            )

            if not result.get("success"):
                return pools

            for pair in result.get("pairs", []):
                liquidity = float(pair.get("liquidity", {}).get("usd", 0) or 0)
                if liquidity < self.min_liquidity:
                    continue

                pool = PoolInfo(
                    chain=chain,
                    dex=pair.get("dexId", "unknown"),
                    pool_address=pair.get("pairAddress", ""),
                    token_symbol=token_symbol,
                    token_address=token_address,
                    quote_token=pair.get("quoteToken", {}).get("symbol", ""),
                    fee_tier=0.003,  # Default, DexScreener doesn't always report
                    liquidity_usd=liquidity,
                    volume_24h=float(pair.get("volume", {}).get("h24", 0) or 0),
                )
                pools.append(pool)

        except Exception as e:
            print(f"Error discovering pools for {token_symbol} on {chain}: {e}")

        # Sort by liquidity descending
        pools.sort(key=lambda p: p.liquidity_usd, reverse=True)
        return pools

    def get_pools(
        self,
        chain: str,
        token_symbol: str,
    ) -> List[PoolInfo]:
        """Get cached pools for a token on a chain."""
        return self._pools.get(chain, {}).get(token_symbol, [])

    def get_all_pools(self) -> Dict[str, Dict[str, List[PoolInfo]]]:
        """Get all cached pools."""
        return self._pools

    def get_pool_count(self) -> int:
        """Get total number of cached pools."""
        return sum(
            len(pools)
            for chain_pools in self._pools.values()
            for pools in chain_pools.values()
        )

    def get_summary(self) -> Dict[str, Any]:
        """Get a summary of the registry state."""
        chain_counts = {}
        dex_counts: Dict[str, int] = {}

        for chain, tokens in self._pools.items():
            chain_total = sum(len(pools) for pools in tokens.values())
            chain_counts[chain] = chain_total

            for pools in tokens.values():
                for pool in pools:
                    dex_counts[pool.dex] = dex_counts.get(pool.dex, 0) + 1

        return {
            "total_pools": self.get_pool_count(),
            "chains": chain_counts,
            "dexes": dex_counts,
            "last_refresh": self._last_refresh.isoformat() if self._last_refresh else None,
            "tokens_per_chain": {
                chain: len(tokens) for chain, tokens in self._pools.items()
            },
        }
