"""Tests for tier-based capability gates."""

from __future__ import annotations

from cybercolleague.capabilities import capabilities_for_tier, current_capabilities


def test_free_tier_can_only_type():
    """Test free tier only allows typed input."""
    caps = capabilities_for_tier("free")

    assert caps.can_type is True
    assert caps.can_see_screen is False
    assert caps.can_voice_input is False
    assert caps.can_voice_reply is False


def test_pro_tier_enables_all_live_capabilities():
    """Test pro tier allows screen and voice capabilities."""
    caps = capabilities_for_tier("pro")

    assert caps.can_type is True
    assert caps.can_see_screen is True
    assert caps.can_voice_input is True
    assert caps.can_voice_reply is True


def test_unknown_tier_degrades_to_free():
    """Test unknown tiers use the safe free capability set."""
    caps = capabilities_for_tier("enterprise")

    assert caps.can_type is True
    assert caps.can_see_screen is False
    assert caps.can_voice_input is False
    assert caps.can_voice_reply is False


def test_current_capabilities_degrades_to_free_when_settings_fail(monkeypatch):
    """Test settings failures do not enable paid capabilities."""

    def fail_settings():
        raise RuntimeError("settings unavailable")

    monkeypatch.setattr("cybercolleague.config.get_settings", fail_settings)

    caps = current_capabilities()

    assert caps.can_type is True
    assert caps.can_see_screen is False
    assert caps.can_voice_input is False
    assert caps.can_voice_reply is False

