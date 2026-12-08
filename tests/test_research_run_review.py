"""Claude's review guards for the setup research run (Dec 4).

- RESEARCH_RUN_LIVE (default off): both Muse routes answer 404 and never reach Muse.
- With accounts required (production), setup's free calls go through the run ledger: the Meta
  client refuses any live call without an operation, so before this fix every verified seller
  got "Create an account and sign in to use live Muse." on step 2.
- The free calls finish as refunded (no run charged); re-runs finish as completed (one run).
- A third onboarding call is refused before any operation opens.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.main import app
from src.clients import meta as meta_module
from src.services import research_posts, research_run, usage_meter
from src.services.accounts import AccountSession
from src.services.seller_profile import build_profile_payload
from tests.test_research_run_step_a import (
    _nplusalpha_entries,
    _public_resolver,
    _similar_sites_transport,
)
from tests.test_research_run_step_b import _FakeCall1AndCall2Client

OWNER = "11111111-2222-4333-8444-555555555555"


class _MeteredFakeClient(_FakeCall1AndCall2Client):
    """Reserves through the ledger before answering, exactly like MetaClient's chat path."""

    async def chat_structured(self, messages: Any, response_model: Any, **kwargs: Any) -> Any:
        await meta_module._reserve_provider("text", self.spark_model, 150_000)
        return await super().chat_structured(messages, response_model, **kwargs)


def _setup(monkeypatch: pytest.MonkeyPatch, *, live: bool) -> dict[str, Any]:
    account = AccountSession(
        user_id=OWNER,
        email="owner@nplusalpha.test",
        email_verified=True,
        access_token="tok",
        session_id=None,
    )
    store: dict[str, Any] = {
        "version": 1,
        "owner_id": OWNER,
        "document": {
            "onboarding": {
                "business_name": "n+alpha",
                "website_url": "https://nplusalpha.com/",
                "creator_kind": "services",
            },
            "preferences": {
                "memory_entries": [e.model_dump(mode="json") for e in _nplusalpha_entries()],
            },
        },
    }
    rpcs: list[tuple[str, dict[str, Any]]] = []

    async def fake_resolve(_req: Any, _resp: Any = None, require_verified: bool = False):
        if not live:
            raise HTTPException(500, "the flag check must come before sign-in")
        return account

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return json.loads(json.dumps(store))

    async def fake_save(_acc: Any, doc: dict[str, Any], **_kw: Any) -> dict[str, Any]:
        store["document"] = json.loads(json.dumps(doc))
        store["version"] += 1
        return json.loads(json.dumps(store))

    free_ledger = {"calls_used": 0, "cost_micros": 0}

    async def fake_rpc(name: str, params: dict[str, Any]) -> dict[str, Any]:
        rpcs.append((name, params))
        if name == "muse_read_setup_budget":
            return {"allowed": True, **free_ledger}
        if name == "muse_reserve_setup_call":
            free_ledger["calls_used"] = max(free_ledger["calls_used"], params["p_legacy_calls"])
            free_ledger["cost_micros"] = max(
                free_ledger["cost_micros"], params["p_legacy_cost_micros"]
            )
            if free_ledger["calls_used"] >= 2:
                raise usage_meter.UsageLimitError(429, "cap")
            return {"allowed": True, "reservation_id": str(uuid4()), **free_ledger}
        if name == "muse_settle_setup_call":
            if params["p_success"]:
                free_ledger["calls_used"] += 1
                free_ledger["cost_micros"] += params["p_cost_micros"]
            return {"allowed": True, "settled": True, **free_ledger}
        if name in {"muse_begin_operation", "muse_begin_setup_operation"}:
            return {"allowed": True, "operation_id": str(uuid4())}
        return {"allowed": True, "reservation_id": str(uuid4())}

    real_verify = research_run.verify_similar_businesses

    async def offline_verify(candidates: Any, **_kw: Any):
        async with httpx.AsyncClient(transport=_similar_sites_transport()) as http:
            return await real_verify(
                candidates,
                seller_website_url="https://nplusalpha.com/",
                http_client=http,
                resolver=_public_resolver,
                admit_scan_batch=_kw.get("admit_scan_batch"),
            )

    fake_client = _MeteredFakeClient()
    monkeypatch.setattr("src.api.setup_steps.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.setup_steps.save_workspace", fake_save)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)
    monkeypatch.setattr(usage_meter, "_rpc", fake_rpc)
    monkeypatch.setattr("src.services.research_run.verify_similar_businesses", offline_verify)
    monkeypatch.setattr("src.services.research_run.get_meta_client", lambda: fake_client)
    monkeypatch.setattr("src.services.research_posts.get_meta_client", lambda: fake_client)
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true" if live else "false")
    return {"store": store, "rpcs": rpcs, "client": fake_client}


def test_research_routes_are_404_until_the_flag_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _setup(monkeypatch, live=False)
    client = TestClient(app)
    headers = {"X-Muse-Owner": OWNER}
    for path in ("/api/v1/setup/market", "/api/v1/setup/posts"):
        resp = client.post(path, json={}, headers=headers)
        assert resp.status_code == 404, (path, resp.text)
        assert "muse" not in resp.json()["detail"].lower()
    assert ctx["client"].calls == []
    assert ctx["rpcs"] == []


def test_free_setup_calls_go_through_the_ledger_and_charge_no_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = _setup(monkeypatch, live=True)
    client = TestClient(app)
    headers = {"X-Muse-Owner": OWNER}

    market = client.post("/api/v1/setup/market", json={"expected_version": 1}, headers=headers)
    assert market.status_code == 200, market.text
    assert market.json()["runs_used"] == 0
    posts = client.post("/api/v1/setup/posts", json={"expected_version": 2}, headers=headers)
    assert posts.status_code == 200, posts.text
    assert posts.json()["runs_used"] == 0

    names = [name for name, _ in ctx["rpcs"]]
    assert (
        names
        == [
            "muse_reserve_setup_call",
            "muse_begin_setup_operation",
            "muse_reserve_setup_provider",
            "muse_settle_setup_call",
            "muse_finish_operation",
        ]
        * 2
    )
    finishes = [p["p_status"] for n, p in ctx["rpcs"] if n == "muse_finish_operation"]
    assert finishes == ["refunded", "refunded"]

    # A third onboarding call is refused before any operation opens or Muse is called.
    before = list(ctx["rpcs"])
    calls_before = len(ctx["client"].calls)
    third = client.post("/api/v1/setup/market", json={"expected_version": 3}, headers=headers)
    assert third.status_code == 429
    assert ctx["rpcs"][:-1] == before
    assert ctx["rpcs"][-1][0] == "muse_reserve_setup_call"
    assert len(ctx["client"].calls) == calls_before

    # A re-run spends one of the seller's runs and finishes as completed.
    rerun = client.post(
        "/api/v1/setup/market", json={"expected_version": 3, "rerun": True}, headers=headers
    )
    assert rerun.status_code == 200, rerun.text
    assert rerun.json()["runs_used"] == 1
    assert ctx["rpcs"][-1] == (
        "muse_finish_operation",
        {"p_operation_id": ctx["rpcs"][-2][1]["p_operation_id"], "p_status": "completed"},
    )


def test_seller_copy_hides_playbook_ids_and_captions_keep_paragraphs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = _setup(monkeypatch, live=True)
    client = TestClient(app)
    headers = {"X-Muse-Owner": OWNER}
    assert client.post("/api/v1/setup/market", json={}, headers=headers).status_code == 200
    body = client.post("/api/v1/setup/posts", json={}, headers=headers).json()
    seen = " ".join(body["log"]) + " ".join(d["why_this_post"] for d in body["drafts"])
    seen += " ".join(c["title"] + c["value"] for c in body["cards"])
    assert body["playbook_cell_id"] not in seen
    assert "playbook" not in seen.lower()
    assert ctx["store"]["document"]["preferences"]["profile_meta"]["research"]["first_posts"]

    caption = research_posts._clean_caption("Line one.\r\n\r\n\r\nLine   two—more.\n")
    assert caption == "Line one.\n\nLine two, more."


def test_profile_payload_says_whether_research_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    def payload() -> dict[str, Any]:
        return build_profile_payload(
            entries=[], business_name="", business_type=None, creator_kind=None
        )

    from src.config import get_settings

    monkeypatch.setenv("RESEARCH_RUN_LIVE", "false")
    get_settings.cache_clear()
    assert payload()["research_run"] is False
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true")
    get_settings.cache_clear()
    assert payload()["research_run"] is True
