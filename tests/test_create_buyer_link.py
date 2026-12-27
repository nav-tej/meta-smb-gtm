"""Create's campaign fallbacks never use a place to share as the buyer's link (Dec 22).

The growth review (PR #62 handoff) found that a campaign's first saved place, even one marked
not allowed, or the page an audience was seen on could become the link in a post. A place to
share is where the seller posts, never where buyers go. Since Dec 24 both fallbacks also skip an
address on a venue host and a place saved on any campaign, whichever candidate it comes through
(tests/test_frontend_followups_e2e.py drives them in a browser).
"""

from pathlib import Path

TODAY_JS = Path(__file__).resolve().parent.parent / "src" / "api" / "static" / "today.js"


def test_create_never_uses_a_place_to_share_as_the_buyer_link() -> None:
    js = TODAY_JS.read_text(encoding="utf-8")
    assert "destinations?.[0]?.url" not in js
    assert "destinations[0].url" not in js
    assert "audCard?.source_url" not in js
    assert "matchedSetupPost.offer_source_url ||" not in js
    assert "safeURL(offerPage" not in js
    assert (
        "const destUrl = fallbackBuyerLink([matchedSetupPost.offer_source_url, ...shopLinks], "
        "placesToShare);" in js
    )
    assert "const destUrl = fallbackBuyerLink([offerPage, ...shopLinks], placesToShare);" in js
