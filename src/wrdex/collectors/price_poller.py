"""
Price Poller - async polling loop for DEX prices.

Fetches current prices for all tracked pools using DexScreener batch API.
"""

import asyncio
import time
from typing import Dict, List, Optional, Any
from datetime import datetime

import httpx

from wrdex.collectors.pool_registry import PoolRegistry, PoolInfo
from wrdex.models.schemas import PriceSnapshot
from wrdex.config import CHAIN_CONFIG, settings


class PricePoller:
    """
    Async price polling loop.

    Fetches prices for all tracked pools every `poll_interval` seconds.
    Uses DexScreener batch API (30 tokens per request) for efficiency.
    """

    def __init__(
        self,
        registry: PoolRegistry,
        poll_interval: float = 5.0,
    ):
        self.registry = registry
        self.poll_interval = poll_interval
        self._client: Optional[httpx.AsyncClient] = None
        self._running = False
        self._latest_prices: Dict[str, PriceSnapshot] = {}  # chain:token:dex -> snapshot

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=30.0)
        return self._client

    async def poll_once(self) -> List[PriceSnapshot]:
        """
        Run a single poll cycle across all chains.

        Returns:
            List of PriceSnapshot for all pools with fresh prices
        """
        snapshots: List[PriceSnapshot] = []
        client = await self._get_client()

        for chain, tokens in self.registry.get_all_pools().items():
            chain_config = CHAIN_CONFIG.get(chain, {})
            dexscreener_chain = chain_config.get("dexscreener_id", chain)

            # Collect all token addresses for batch lookup
            token_addresses = []
            address_to_symbol: Dict[str, str] = {}

            for token_symbol, pools in tokens.items():
                if pools:
                    addr = pools[0].token_address
                    token_addresses.append(addr)
                    address_to_symbol[addr.lower()] = token_symbol

            if not token_addresses:
                continue

            # Batch fetch from DexScreener (max 30 per request)
            for i in range(0, len(token_addresses), 30):
                batch = token_addresses[i:i + 30]
                chain_snapshots = await self._fetch_batch_prices(
                    client=client,
                    chain=chain,
                    dexscreener_chain=dexscreener_chain,
                    token_addresses=batch,
                    address_to_symbol=address_to_symbol,
                )
                snapshots.extend(chain_snapshots)

        # Update latest prices cache
        for snapshot in snapshots:
            key = f"{snapshot.chain}:{snapshot.token_symbol}:{snapshot.dex}"
            self._latest_prices[key] = snapshot

        return snapshots

    async def _fetch_batch_prices(
        self,
        client: httpx.AsyncClient,
        chain: str,
        dexscreener_chain: str,
        token_addresses: List[str],
        address_to_symbol: Dict[str, str],
    ) -> List[PriceSnapshot]:
        """Fetch prices for a batch of tokens from DexScreener."""
        snapshots: List[PriceSnapshot] = []

        try:
            addresses = ",".join(token_addresses)
            url = f"https://api.dexscreener.com/tokens/v1/{dexscreener_chain}/{addresses}"

            response = await client.get(url)
            response.raise_for_status()
            data = response.json()

            now = datetime.utcnow()
            pairs = data if isinstance(data, list) else data.get("pairs", [])

            for pair in pairs:
                base_token = pair.get("baseToken", {})
                token_addr = base_token.get("address", "").lower()
                token_symbol = address_to_symbol.get(
                    token_addr,
                    base_token.get("symbol", "UNKNOWN"),
                )

                price_usd = float(pair.get("priceUsd", 0) or 0)
                if price_usd <= 0:
                    continue

                snapshot = PriceSnapshot(
                    timestamp=now,
                    chain=chain,
                    dex=pair.get("dexId", "unknown"),
                    pool_address=pair.get("pairAddress", ""),
                    token_symbol=token_symbol,
                    token_address=token_addr,
                    price_usd=price_usd,
                    liquidity_usd=float(pair.get("liquidity", {}).get("usd", 0) or 0),
                    volume_24h=float(pair.get("volume", {}).get("h24", 0) or 0),
                    source="dexscreener",
                )
                snapshots.append(snapshot)

        except Exception as e:
            print(f"Error fetching batch prices for {chain}: {e}")

        return snapshots

    def get_latest_prices(self) -> Dict[str, Dict[str, PriceSnapshot]]:
        """Get latest prices organized by token -> dex."""
        result: Dict[str, Dict[str, PriceSnapshot]] = {}

        for key, snapshot in self._latest_prices.items():
            token = snapshot.token_symbol
            dex = snapshot.dex

            if token not in result:
                result[token] = {}
            result[token][dex] = snapshot

        return result

    def get_price_matrix(self) -> Dict[str, Dict[str, float]]:
        """Get price matrix: token -> {dex: price_usd}."""
        matrix: Dict[str, Dict[str, float]] = {}

        for key, snapshot in self._latest_prices.items():
            token = snapshot.token_symbol
            dex_label = f"{snapshot.chain}:{snapshot.dex}"

            if token not in matrix:
                matrix[token] = {}
            matrix[token][dex_label] = snapshot.price_usd

        return matrix

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
