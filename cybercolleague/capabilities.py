"""Tier-based product capability gates."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Capabilities:
    """What the current tier is allowed to use."""

    can_type: bool
    can_see_screen: bool
    can_voice_input: bool
    can_voice_reply: bool


def capabilities_for_tier(tier: str) -> Capabilities:
    """Map a tier name to capabilities. Unknown tier degrades safely to free."""
    pro = tier.strip().lower() == "pro"
    return Capabilities(
        can_type=True,
        can_see_screen=pro,
        can_voice_input=pro,
        can_voice_reply=pro,
    )


def current_capabilities() -> Capabilities:
    """Return capabilities from settings, degrading safely to free."""
    try:
        from cybercolleague.config import get_settings

        tier = getattr(get_settings(), "tier", "free")
    except Exception:  # noqa: BLE001 - capability lookup must be safe at import time.
        tier = "free"
    return capabilities_for_tier(tier)

