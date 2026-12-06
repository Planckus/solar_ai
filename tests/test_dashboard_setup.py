"""Dashboard set-up helpers."""
from __future__ import annotations


def test_legacy_dashboard_detection_and_relink():
    """v1.33.0 — the legacy /battery-arbitrage dashboard is recognised by its
    Solar AI cards and its own links are pointed at /solar-ai."""
    from custom_components.battery_arbitrage import dashboard_setup as ds

    legacy = {"views": [{"path": "hjem", "cards": [
        {"type": "custom:solar-ai-nav-card", "items": [
            {"path": "/battery-arbitrage/priser"},
            {"path": "/config/integrations/integration/battery_arbitrage"}]}]}]}
    assert ds._uses_solar_ai_cards(legacy)
    assert not ds._uses_solar_ai_cards({"views": [{"cards": [{"type": "entities"}]}]})
    moved = ds._relink_legacy(legacy)
    items = moved["views"][0]["cards"][0]["items"]
    assert items[0]["path"] == "/solar-ai/priser"
    assert items[1]["path"] == "/config/integrations/integration/battery_arbitrage"
