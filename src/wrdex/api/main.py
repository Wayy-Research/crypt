"""
wrdex FastAPI application.

Serves real-time DEX prices, arbitrage opportunities, and gas data
via REST endpoints and WebSocket streams.

Usage:
    uvicorn wrdex.api.main:app --reload --port 8000
"""

import asyncio
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, List, Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from wrdex.collectors.pool_registry import PoolRegistry
from wrdex.collectors.price_poller import PricePoller
from wrdex.collectors.gas_oracle import GasOracle
from wrdex.engine.arb_detector import ArbDetector
from wrdex.storage.ring_buffer import RingBuffer
from wrdex.config import settings


# Global state
registry = PoolRegistry(min_liquidity_usd=settings.min_liquidity_usd)
poller = PricePoller(registry=registry, poll_interval=settings.poll_interval_seconds)
gas_oracle = GasOracle()
arb_detector = ArbDetector(
    gas_oracle=gas_oracle,
    min_spread_bps=settings.min_spread_bps,
    default_trade_size=settings.default_trade_size_usd,
)
ring_buffer = RingBuffer(max_size=10000)

# Latest scan results
latest_opportunities: List[Dict[str, Any]] = []
latest_scan_result: Dict[str, Any] = {
    "timestamp": datetime.utcnow().isoformat(),
    "tokens_scanned": 0,
    "pools_checked": 0,
    "opportunities_found": 0,
    "top_opportunity_bps": 0,
    "cycle_duration_ms": 0,
}

# WebSocket connections
ws_price_clients: List[WebSocket] = []
ws_arb_clients: List[WebSocket] = []


async def poll_loop() -> None:
    """Background polling loop."""
    global latest_opportunities, latest_scan_result

    # Initial pool discovery
    print(f"[wrdex] Discovering pools on {settings.active_chains}...")
    pool_count = registry.refresh(chains=settings.active_chains)
    print(f"[wrdex] Found {pool_count} pools across {len(settings.active_chains)} chains")

    while True:
        try:
            start = time.time()

            # Refresh registry if stale
            if registry.needs_refresh():
                registry.refresh(chains=settings.active_chains)

            # Poll prices
            snapshots = await poller.poll_once()
            ring_buffer.append(snapshots)

            # Update native token prices for gas oracle
            price_matrix = poller.get_price_matrix()
            native_prices: Dict[str, float] = {}
            for token_prices in price_matrix.values():
                for dex_label, price in token_prices.items():
                    # Extract native token prices
                    pass
            for key, snap in poller._latest_prices.items():
                if snap.token_symbol in ("WETH", "ETH"):
                    native_prices["ETH"] = snap.price_usd
                elif snap.token_symbol in ("WBNB", "BNB"):
                    native_prices["BNB"] = snap.price_usd
                elif snap.token_symbol in ("WMATIC", "MATIC"):
                    native_prices["MATIC"] = snap.price_usd
                elif snap.token_symbol == "SOL":
                    native_prices["SOL"] = snap.price_usd
            gas_oracle.update_native_prices(native_prices)

            # Detect arb opportunities
            opportunities = arb_detector.scan(snapshots)
            latest_opportunities = [o.to_dict() for o in opportunities]

            elapsed_ms = (time.time() - start) * 1000
            latest_scan_result = {
                "timestamp": datetime.utcnow().isoformat(),
                "tokens_scanned": len(set(s.token_symbol for s in snapshots)),
                "pools_checked": len(snapshots),
                "opportunities_found": len(opportunities),
                "top_opportunity_bps": opportunities[0].spread_bps if opportunities else 0,
                "cycle_duration_ms": round(elapsed_ms, 1),
            }

            # Broadcast to WebSocket clients
            prices_data = [s.model_dump(mode="json") for s in snapshots]
            await _broadcast(ws_price_clients, prices_data)
            await _broadcast(ws_arb_clients, latest_opportunities)

            if opportunities:
                top = opportunities[0]
                print(
                    f"[wrdex] Scan: {len(snapshots)} prices, "
                    f"{len(opportunities)} arbs, "
                    f"top={top.spread_bps}bps {top.token_symbol} "
                    f"({top.buy_dex}->{top.sell_dex}), "
                    f"{elapsed_ms:.0f}ms"
                )

        except Exception as e:
            print(f"[wrdex] Poll error: {e}")

        await asyncio.sleep(settings.poll_interval_seconds)


async def _broadcast(clients: List[WebSocket], data: Any) -> None:
    """Broadcast data to all connected WebSocket clients."""
    import json

    if not clients:
        return

    message = json.dumps(data, default=str)
    disconnected = []

    for ws in clients:
        try:
            await ws.send_text(message)
        except Exception:
            disconnected.append(ws)

    for ws in disconnected:
        clients.remove(ws)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start background polling on startup."""
    task = asyncio.create_task(poll_loop())
    yield
    task.cancel()
    await poller.close()


app = FastAPI(
    title="wrdex - Cross-DEX Arbitrage Scanner",
    description="Real-time cross-DEX crypto arbitrage detection API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# === REST Endpoints ===


@app.get("/api/prices")
async def get_prices() -> List[Dict[str, Any]]:
    """Get latest prices for all tracked tokens across DEXes."""
    snapshots = []
    for key, snap in poller._latest_prices.items():
        snapshots.append(snap.model_dump(mode="json"))
    return snapshots


@app.get("/api/prices/{token}")
async def get_token_prices(token: str) -> List[Dict[str, Any]]:
    """Get latest prices for a specific token across DEXes."""
    snapshots = []
    for key, snap in poller._latest_prices.items():
        if snap.token_symbol.upper() == token.upper():
            snapshots.append(snap.model_dump(mode="json"))
    return snapshots


@app.get("/api/arb/opportunities")
async def get_opportunities(
    min_spread_bps: int = 0,
    chain: str = "",
    token: str = "",
) -> List[Dict[str, Any]]:
    """Get current arbitrage opportunities."""
    opps = latest_opportunities

    if min_spread_bps > 0:
        opps = [o for o in opps if o.get("spread_bps", 0) >= min_spread_bps]
    if chain:
        opps = [o for o in opps if o.get("chain", "") == chain]
    if token:
        opps = [o for o in opps if o.get("token_symbol", "").upper() == token.upper()]

    return opps


@app.get("/api/gas")
async def get_gas() -> Dict[str, float]:
    """Get current gas costs per chain (USD per swap)."""
    return gas_oracle.get_all_gas_costs()


@app.get("/api/status")
async def get_status() -> Dict[str, Any]:
    """Get scanner status."""
    return latest_scan_result


@app.get("/api/registry")
async def get_registry() -> Dict[str, Any]:
    """Get pool registry summary."""
    return registry.get_summary()


@app.get("/api/price-matrix")
async def get_price_matrix() -> Dict[str, Dict[str, float]]:
    """Get price matrix: token -> {chain:dex: price}."""
    return poller.get_price_matrix()


@app.get("/api/spread-history/{token}")
async def get_spread_history(token: str, minutes: int = 60):
    """Get spread history for a token."""
    df = ring_buffer.get_spread_history(token.upper(), window_minutes=minutes)
    if df.is_empty():
        return []
    return df.to_dicts()


# === WebSocket Endpoints ===


@app.websocket("/ws/prices")
async def ws_prices(websocket: WebSocket):
    """WebSocket stream for real-time prices."""
    await websocket.accept()
    ws_price_clients.append(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_price_clients.remove(websocket)


@app.websocket("/ws/arb")
async def ws_arb(websocket: WebSocket):
    """WebSocket stream for arb opportunities."""
    await websocket.accept()
    ws_arb_clients.append(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_arb_clients.remove(websocket)


# === Health ===


@app.get("/health")
async def health():
    """Health check."""
    return {"status": "ok", "service": "wrdex"}
