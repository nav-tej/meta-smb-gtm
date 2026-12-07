"""Scan and note keywords match whole words only.

Before Dec 7 "art" matched "startups" and "print" matched "sprint", so the free page read told a
consultant their work "may appeal to gift and home-decor buyers" (now on the guest home demo).
"custom" matched "customers", so "I want more customers" proposed a commissions goal.
"""

from __future__ import annotations

from src.services.seller_memory import extract_scan_proposals, parse_context_to_proposals


def _scan(titles: list[str]) -> dict[str, str]:
    out = extract_scan_proposals(
        business_name="Ridgeline Advisory",
        primary_url="https://example.com/",
        channel_results=[{"status": "fetched", "pages_found": len(titles)}],
        discovered_items=[
            {"title": t, "url": f"https://example.com/{i}"} for i, t in enumerate(titles)
        ],
        detected_price_hints=[],
    )
    return {e.id: e.value for e in out["proposed_entries"]}


def test_services_titles_get_no_gift_audience_guess() -> None:
    ids = _scan(["Launch sprint", "Fractional CMO for climate startups", "Smart partnerships"])
    assert "interp-gift-fit" not in ids


def test_art_and_print_titles_still_get_the_gift_audience_guess() -> None:
    ids = _scan(["Golden Temple print", "Ek Onkar art", "Watercolors of Punjab"])
    assert ids.get("interp-gift-fit") == (
        "Work on these pages may appeal to gift and home-decor buyers"
    )


def _goals(text: str) -> list[str]:
    out = parse_context_to_proposals(text)
    return [e.value for e in out["proposed_entries"] if e.key == "goal"]


def test_customers_is_not_a_commission_goal() -> None:
    assert "Get more custom commissions" not in _goals("I want more customers this month.")


def test_commissioned_portraits_are_a_commission_goal() -> None:
    assert "Get more custom commissions" in _goals("I take commissioned portraits of pets.")
