"""Tests for wrdex configuration."""

import pytest

from wrdex.config import (
    WATCHED_TOKENS,
    DEX_FEES,
    SWAP_GAS_UNITS,
    CHAIN_CONFIG,
    WrdexSettings,
    settings,
)


class TestConfig:
    """Tests for configuration constants."""

    def test_watched_tokens_has_all_chains(self):
        expected_chains = {"ethereum", "arbitrum", "base", "bsc", "polygon", "solana"}
        assert set(WATCHED_TOKENS.keys()) == expected_chains

    def test_watched_tokens_addresses_are_valid(self):
        """Token addresses should be non-empty strings."""
        for chain, tokens in WATCHED_TOKENS.items():
            assert len(tokens) > 0, f"{chain} has no tokens"
            for symbol, address in tokens.items():
                assert len(address) > 10, f"{chain}/{symbol} has short address: {address}"

    def test_dex_fees_positive(self):
        for dex, fee in DEX_FEES.items():
            assert 0 < fee < 1.0, f"{dex} fee {fee} out of range"

    def test_swap_gas_units_reasonable(self):
        for dex, units in SWAP_GAS_UNITS.items():
            assert 50000 <= units <= 500000, f"{dex} gas units {units} out of range"

    def test_chain_config_has_native_tokens(self):
        for chain, config in CHAIN_CONFIG.items():
            assert "native_token" in config, f"{chain} missing native_token"
            assert "dexscreener_id" in config, f"{chain} missing dexscreener_id"
            assert "geckoterminal_id" in config, f"{chain} missing geckoterminal_id"

    def test_settings_defaults(self):
        s = WrdexSettings()
        assert s.poll_interval_seconds == 5.0
        assert s.min_spread_bps == 10
        assert s.default_trade_size_usd == 1000.0
        assert len(s.active_chains) == 6
        assert "ethereum" in s.active_chains
        assert "solana" in s.active_chains

    def test_settings_cors_origins(self):
        s = WrdexSettings()
        assert "http://localhost:3000" in s.cors_origins

    def test_global_settings_instance(self):
        assert settings.api_port == 8000
