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


def test_sidebar_order_gives_the_new_dashboard_the_old_place():
    from custom_components.battery_arbitrage import dashboard_setup as ds

    sidebar = {"panelOrder": ["dashboard-dorlas", "dashboard-lys", "battery-arbitrage", "energy"],
               "hiddenPanels": ["lovelace"]}
    moved = ds._sidebar_order_moved(sidebar)
    assert moved["panelOrder"] == ["dashboard-dorlas", "dashboard-lys", "solar-ai", "energy"]
    assert moved["hiddenPanels"] == ["lovelace"]


def test_sidebar_order_without_the_legacy_entry_is_left_alone():
    from custom_components.battery_arbitrage import dashboard_setup as ds

    assert ds._sidebar_order_moved({"panelOrder": ["dashboard-lys", "energy"]}) is None
    assert ds._sidebar_order_moved(None) is None
    assert ds._sidebar_order_moved({"hiddenPanels": []}) is None


def test_sidebar_order_with_both_entries_drops_the_legacy_one():
    from custom_components.battery_arbitrage import dashboard_setup as ds

    moved = ds._sidebar_order_moved({"panelOrder": ["battery-arbitrage", "energy", "solar-ai"]})
    assert moved["panelOrder"] == ["energy", "solar-ai"]
