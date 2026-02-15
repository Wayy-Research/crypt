"""Configuration for wrdex."""

from typing import List, Dict, Optional
from pydantic_settings import BaseSettings
from pydantic import Field


# Major token addresses by chain
WATCHED_TOKENS: Dict[str, Dict[str, str]] = {
    "ethereum": {
        "WETH": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
        "USDC": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
        "USDT": "0xdAC17F958D2ee523a2206206994597C13D831ec7",
        "WBTC": "0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599",
        "DAI": "0x6B175474E89094C44Da98b954EedeAC495271d0F",
        "LINK": "0x514910771AF9Ca656af840dff83E8264EcF986CA",
        "UNI": "0x1f9840a85d5aF5bf1D1762F925BDADdC4201F984",
        "AAVE": "0x7Fc66500c84A76Ad7e9c93437bFc5Ac33E2DDaE9",
        "MKR": "0x9f8F72aA9304c8B593d555F12eF6589cC3A579A2",
        "SNX": "0xC011a73ee8576Fb46F5E1c5751cA3B9Fe0af2a6F",
    },
    "arbitrum": {
        "WETH": "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1",
        "USDC": "0xaf88d065e77c8cC2239327C5EDb3A432268e5831",
        "USDT": "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9",
        "WBTC": "0x2f2a2543B76A4166549F7aaB2e75Bef0aefC5B0f",
        "ARB": "0x912CE59144191C1204E64559FE8253a0e49E6548",
        "GMX": "0xfc5A1A6EB076a2C7aD06eD22C90d7E710E35ad0a",
        "LINK": "0xf97f4df75117a78c1A5a0DBb814Af92458539FB4",
    },
    "base": {
        "WETH": "0x4200000000000000000000000000000000000006",
        "USDC": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
        "AERO": "0x940181a94A35A4569E4529A3CDfB74e38FD98631",
        "cbETH": "0x2Ae3F1Ec7F1F5012CFEab0185bfc7aa3cf0DEc22",
    },
    "bsc": {
        "WBNB": "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c",
        "USDT": "0x55d398326f99059fF775485246999027B3197955",
        "USDC": "0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d",
        "BTCB": "0x7130d2A12B9BCbFAe4f2634d864A1Ee1Ce3Ead9c",
        "ETH": "0x2170Ed0880ac9A755fd29B2688956BD959F933F8",
        "CAKE": "0x0E09FaBB73Bd3Ade0a17ECC321fD13a19e81cE82",
    },
    "polygon": {
        "WMATIC": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270",
        "WETH": "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619",
        "USDC": "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359",
        "USDT": "0xc2132D05D31c914a87C6611C10748AEb04B58e8F",
        "WBTC": "0x1BFD67037B42Cf73acF2047067bd4F2C47D9BfD6",
    },
    "solana": {
        "SOL": "So11111111111111111111111111111111111111112",
        "USDC": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
        "USDT": "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
        "JUP": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
        "BONK": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
    },
}

# DEX fee tiers
DEX_FEES: Dict[str, float] = {
    "uniswap_v3_001": 0.0001,  # 0.01%
    "uniswap_v3_005": 0.0005,  # 0.05%
    "uniswap_v3_030": 0.003,   # 0.3%
    "uniswap_v3_100": 0.01,    # 1.0%
    "sushiswap": 0.003,         # 0.3%
    "pancakeswap_v3": 0.0025,   # 0.25%
    "curve": 0.0004,            # 0.04% (stableswap)
    "balancer": 0.003,          # varies
    "aerodrome": 0.003,         # varies
    "camelot": 0.003,           # varies
    "trader_joe": 0.003,        # varies
    "raydium": 0.0025,          # 0.25%
    "orca": 0.003,              # 0.3%
}

# Estimated gas units per swap by DEX
SWAP_GAS_UNITS: Dict[str, int] = {
    "uniswap_v3": 150000,
    "sushiswap": 120000,
    "curve": 300000,
    "pancakeswap_v3": 150000,
    "balancer": 200000,
    "aerodrome": 150000,
    "camelot": 150000,
    "trader_joe": 150000,
    "raydium": 200000,  # Solana compute units (different model)
    "orca": 200000,
}

# Chain-specific settings
CHAIN_CONFIG: Dict[str, Dict[str, str]] = {
    "ethereum": {
        "native_token": "ETH",
        "gas_api": "https://api.etherscan.io/api?module=gastracker&action=gasoracle",
        "block_time_seconds": "12",
        "dexscreener_id": "ethereum",
        "geckoterminal_id": "eth",
    },
    "arbitrum": {
        "native_token": "ETH",
        "gas_api": "https://api.arbiscan.io/api?module=proxy&action=eth_gasPrice",
        "block_time_seconds": "0.25",
        "dexscreener_id": "arbitrum",
        "geckoterminal_id": "arbitrum",
    },
    "base": {
        "native_token": "ETH",
        "gas_api": "https://api.basescan.org/api?module=proxy&action=eth_gasPrice",
        "block_time_seconds": "2",
        "dexscreener_id": "base",
        "geckoterminal_id": "base",
    },
    "bsc": {
        "native_token": "BNB",
        "gas_api": "https://api.bscscan.com/api?module=gastracker&action=gasoracle",
        "block_time_seconds": "3",
        "dexscreener_id": "bsc",
        "geckoterminal_id": "bsc",
    },
    "polygon": {
        "native_token": "MATIC",
        "gas_api": "https://api.polygonscan.com/api?module=gastracker&action=gasoracle",
        "block_time_seconds": "2",
        "dexscreener_id": "polygon",
        "geckoterminal_id": "polygon_pos",
    },
    "solana": {
        "native_token": "SOL",
        "gas_api": "",  # Solana uses different fee model
        "block_time_seconds": "0.4",
        "dexscreener_id": "solana",
        "geckoterminal_id": "solana",
    },
}


class WrdexSettings(BaseSettings):
    """wrdex configuration settings."""

    # Polling
    poll_interval_seconds: float = 5.0
    batch_write_interval_seconds: float = 30.0

    # Rate limits
    dexscreener_rpm: int = 300
    geckoterminal_rpm: int = 30

    # Arb detection
    min_spread_bps: int = 10  # 0.1% minimum spread to flag
    min_liquidity_usd: float = 10000.0
    max_slippage_bps: int = 50  # 0.5% max slippage estimate
    default_trade_size_usd: float = 1000.0

    # Chains to monitor
    active_chains: List[str] = [
        "ethereum", "arbitrum", "base", "bsc", "polygon", "solana"
    ]

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: List[str] = ["http://localhost:3000", "http://localhost:5173"]

    # Database (Supabase)
    supabase_url: Optional[str] = None
    supabase_key: Optional[str] = None
    database_url: Optional[str] = None

    # Redis (optional, for fan-out)
    redis_url: Optional[str] = None

    model_config = {"env_prefix": "WRDEX_", "env_file": ".env"}


settings = WrdexSettings()
