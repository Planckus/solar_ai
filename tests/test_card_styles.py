"""v1.33.0 — the card style options, their translations and the themes in the
card bundle must stay in step."""
from __future__ import annotations

import json
import re
from pathlib import Path

from custom_components.battery_arbitrage import const as C

BASE = Path(__file__).resolve().parent.parent / "custom_components" / "battery_arbitrage"


def _themes_in_bundle() -> set[str]:
    js = (BASE / "www" / "solar-ai-cards.js").read_text(encoding="utf-8")
    block = js.split("const SAI_THEMES = {", 1)[1].split("\n  };", 1)[0]
    return set(re.findall(r"^    (\w+): \{", block, re.M))


def test_every_option_is_translated():
    for name in ("translations/en.json", "translations/da.json", "strings.json"):
        states = json.loads((BASE / name).read_text(encoding="utf-8"))[
            "entity"]["select"]["card_style"]["state"]
        assert set(states) == set(C.CARD_STYLE_OPTIONS), name


def test_every_colour_theme_is_defined_in_the_bundle():
    colour_themes = set(C.CARD_STYLE_OPTIONS) - {C.CARD_STYLE_NATIVE, C.CARD_STYLE_ROUNDED}
    assert _themes_in_bundle() == colour_themes


def test_default_is_glass():
    # v1.36.0 — Glass is the default card style (Native before).
    assert C.DEFAULT_CARD_STYLE == C.CARD_STYLE_GLASS
