"""
Pydantic schemas for wrdex internal use.

These extend the wrdata schemas (DexPoolPrice, ArbOpportunity, etc.)
with wrdex-specific models for the polling loop and API.
"""

from datetime import datetime
from typing import List, Dict, Optional, Any
from pydantic import BaseModel, ConfigDict


class PriceSnapshot(BaseModel):
    """A single price poll result for one pool."""

    timestamp: datetime
    chain: str
    dex: str
    pool_address: str
    token_symbol: str
    token_address: str
    price_usd: float
    liquidity_usd: float = 0.0
    volume_24h: float = 0.0
    fee_tier: float = 0.003
    source: str = "dexscreener"  # 'dexscreener' or 'geckoterminal'

    model_config = ConfigDict(from_attributes=True)


class ScanResult(BaseModel):
    """Result of a single arb scan cycle."""

    timestamp: datetime
    cycle_duration_ms: float
    tokens_scanned: int
    pools_checked: int
    opportunities_found: int
    top_opportunity_bps: int = 0
    errors: List[str] = []


class DashboardState(BaseModel):
    """Current state for the dashboard."""

    last_updated: datetime
    active_chains: List[str]
    tokens_tracked: int
    pools_tracked: int
    scan_cycle_ms: float = 0.0
    opportunities: List[Dict[str, Any]] = []
    price_matrix: Dict[str, Dict[str, float]] = {}  # token -> {dex: price}
    gas_prices: Dict[str, float] = {}  # chain -> gas_usd
