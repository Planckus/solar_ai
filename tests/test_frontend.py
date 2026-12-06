"""v1.35.0 — the card bundle URL carries a content hash, so a changed bundle
is fetched again even when the version is unchanged."""
from __future__ import annotations

from custom_components.battery_arbitrage import frontend


def test_digest_follows_the_content(tmp_path):
    f = tmp_path / "solar-ai-cards.js"
    f.write_text("a", encoding="utf-8")
    first = frontend._bundle_digest(f)
    f.write_text("b", encoding="utf-8")
    second = frontend._bundle_digest(f)
    assert len(first) == 8 and first != second


def test_missing_file_gives_no_digest(tmp_path):
    assert frontend._bundle_digest(tmp_path / "missing.js") == ""
