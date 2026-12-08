"""v1.34.0 — the price card replaces the two price matrices on the Prices page."""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parent.parent / "custom_components" / "battery_arbitrage"


def _bundle() -> str:
    return (BASE / "www" / "solar-ai-cards.js").read_text(encoding="utf-8")


def _prices_view(lang: str) -> list[dict]:
    dash = yaml.safe_load((BASE / "dashboards" / f"dashboard_{lang}.yaml").read_text(encoding="utf-8"))
    view = next(v for v in dash["views"] if v.get("path") == "priser")
    return view["cards"][0]["cards"]


def test_bundle_registers_the_price_card():
    js = _bundle()
    assert "customElements.define('solar-ai-price-card', SolarAiPriceCard)" in js
    assert "type: 'solar-ai-price-card'" in js


def test_price_card_strings_exist_in_both_languages():
    js = _bundle()
    block = js.split("const PRICE_L10N = {", 1)[1].split("\n  };", 1)[0]
    en = block.split("en: {", 1)[1].split("},", 1)[0]
    da = block.split("da: {", 1)[1].split("},", 1)[0]
    assert set(re.findall(r"(\w+):", en)) == set(re.findall(r"(\w+):", da))


def test_prices_page_starts_with_the_price_card():
    entity_map = json.loads((BASE / "dashboards" / "entity_map.json").read_text(encoding="utf-8"))
    for lang in ("da", "en"):
        cards = _prices_view(lang)
        first = cards[0]
        assert first["type"] == "custom:solar-ai-price-card", lang
        assert first["entity"] in entity_map
        assert first["plan_entity"] in entity_map
        heatmaps = [c for c in cards if c.get("type") == "custom:solar-ai-grid-card"
                    and c.get("mode") == "heatmap"]
        assert heatmaps == [], lang
        price_charts = [c for c in cards if c.get("type") == "custom:solar-ai-chart-card"
                        and any(x.get("entity") == "sensor.solar_ai_24h_priskort"
                                for x in c.get("series", []))]
        assert price_charts == [], lang


def test_price_card_needs_no_entity_ids():
    """v1.39.0 — entity and plan_entity are optional and resolved by translation key."""
    js = _bundle()
    card = js.split("class SolarAiPriceCard", 1)[1].split("customElements.define('solar-ai-price-card'", 1)[0]
    assert "entity is required" not in card
    assert "static getStubConfig() { return {}; }" in card
    assert "resolveEntityId(hass, c.entity, 'sensor', 'price_forecast')" in card
    assert "resolveEntityId(hass, c.plan_entity, 'sensor', 'todays_plan')" in card
    # The render path reads the resolved ids, never the raw config.
    render = card.split("_render() {", 1)[1]
    assert "c.entity" not in render and "c.plan_entity" not in render
    # The lookup keys are the ones the dashboard resolves the same sensors by.
    entity_map = json.loads((BASE / "dashboards" / "entity_map.json").read_text(encoding="utf-8"))
    for lang in ("da", "en"):
        first = _prices_view(lang)[0]
        assert entity_map[first["entity"]] == "price_forecast"
        assert entity_map[first["plan_entity"]] == "todays_plan"


def test_entity_lookup_matches_solar_ai_platform_and_domain():
    js = _bundle()
    fn = js.split("function solarAiEntityId(", 1)[1].split("\n  }\n", 1)[0]
    assert "e.platform === 'battery_arbitrage'" in fn
    assert "e.translation_key === key" in fn
    assert "startsWith(domain + '.')" in fn
