#!/usr/bin/env python3
"""Run base browser audit plus bounded, memory-only account acceptance cases.

No auth service is connected. Identity changes are supplied through /account/me;
the real account adapter refreshes, emits events, and reloads the real editors.
Only workspace PUT and signout POST are intercepted; signup/payment stay denied.
"""

from __future__ import annotations

import json
from copy import deepcopy
from urllib.parse import urlsplit

from launch_browser_audit import CAPTION, HOOK, Audit, main
from playwright.sync_api import Page, expect


class AccountAudit(Audit):
    def run(self, name: str, width: int, callback: object, configured: bool = False) -> None:
        self.owner = None
        self.workspaces = {}
        self.writes = []
        self.race = None
        super().run(name, width, callback, configured)

    def seller_business_name(self, owner: str | None) -> str:
        if owner == "qa-a":
            return "Qa A Studio"
        if owner == "qa-b":
            return "Qa B Ceramics"
        return f"{owner} Studio" if owner else ""

    def route(self, route: object) -> None:
        req = route.request
        url = urlsplit(req.url)
        if (
            f"{url.scheme}://{url.netloc}" != self.origin
            or url.query
            or url.path
            not in (
                "/api/v1/account/me",
                "/api/v1/account/workspace",
                "/api/v1/account/signout",
                "/api/v1/seller-memory",
                "/api/v1/seller-memory/recommend",
            )
        ):
            super().route(route)
            return
        record = {"method": req.method, "path": url.path, "fixture": True, "owner": self.owner}
        self.requests.append(record)
        if url.path.endswith("/me") and req.method == "GET":
            route.fulfill(
                json={
                    "configured": self.account_configured,
                    "user": {
                        "id": self.owner,
                        "email": self.owner + "@example.test",
                        "email_verified": True,
                    }
                    if self.owner
                    else None,
                    "usage": None,
                    "live_available": False,
                }
            )
        elif url.path.endswith("/signout") and req.method == "POST":
            self.owner = None
            route.fulfill(json={"ok": True})
        elif url.path.endswith("/workspace") and req.method in ("GET", "PUT"):
            if not self.owner:
                route.fulfill(status=401, json={"detail": "Fixture session expired"})
                return
            workspace = self.workspaces.setdefault(self.owner, {"version": 0, "document": {}})
            if req.method == "GET":
                route.fulfill(json=deepcopy(workspace))
                return
            payload = req.post_data_json
            self.writes.append({"owner": self.owner, **deepcopy(payload)})
            if self.race is not None:
                # Another device commits between the editor's read and conditional PUT.
                workspace.update(document=deepcopy(self.race), version=workspace["version"] + 1)
                self.race = None
            record["expected_version"] = payload.get("expected_version")
            if payload.get("expected_version") != workspace["version"]:
                record["status"] = 409
                route.fulfill(status=409, json={"detail": "Fixture workspace conflict"})
            else:
                workspace.update(
                    document=deepcopy(payload["document"]), version=workspace["version"] + 1
                )
                record["status"] = 200
                route.fulfill(json=deepcopy(workspace))
        elif url.path == "/api/v1/seller-memory" and req.method == "GET":
            header_owner = req.headers.get("x-muse-owner")
            if self.owner and header_owner and header_owner != self.owner:
                record["status"] = 409
                route.fulfill(status=409, json={"detail": "Workspace owner mismatch"})
                return
            if not self.owner:
                record["status"] = 200
                route.fulfill(
                    json={
                        "authenticated": False,
                        "owner_id": None,
                        "version": 0,
                        "business_name": "",
                        "preferences": {"memory_entries": [], "suggested_updates": []},
                        "voice_profile": {},
                        "memory_entries": [],
                        "competitor_entries": [],
                        "suggested_updates": [],
                        "dismiss_signals": [],
                    }
                )
                return
            workspace = self.workspaces.get(self.owner, {"version": 0, "document": {}})
            biz_name = self.seller_business_name(self.owner)
            entry = {
                "id": f"mem-{self.owner}",
                "category": "goal",
                "summary": f"{biz_name} seasonal launch focus",
                "source": "fixture",
            }
            record["status"] = 200
            route.fulfill(
                json={
                    "authenticated": True,
                    "owner_id": self.owner,
                    "version": int(workspace.get("version") or 0),
                    "business_name": biz_name,
                    "preferences": {"memory_entries": [entry], "suggested_updates": []},
                    "voice_profile": {"owner_id": self.owner, "tone": f"{self.owner}-voice"},
                    "memory_entries": [entry],
                    "competitor_entries": [],
                    "suggested_updates": [],
                    "dismiss_signals": [],
                }
            )
        elif url.path == "/api/v1/seller-memory/recommend" and req.method == "POST":
            header_owner = req.headers.get("x-muse-owner")
            if self.owner and header_owner and header_owner != self.owner:
                record["status"] = 409
                route.fulfill(status=409, json={"detail": "Workspace owner mismatch"})
                return
            payload = req.post_data_json or {}
            biz_name = (
                self.seller_business_name(self.owner)
                if self.owner
                else str(payload.get("business_name") or "Your Studio")
            )
            record["status"] = 200
            route.fulfill(
                json={
                    "owner_id": self.owner,
                    "business_name": biz_name,
                    "recommendations": [
                        {
                            "id": f"rec-{self.owner or 'guest'}-1",
                            "impact": "high",
                            "title": f"Next post for {biz_name}",
                            "reason": "Owner-scoped fixture recommendation.",
                            "goal": "story",
                        }
                    ],
                    "generated_at": "2026-11-16T12:00:00+00:00",
                    "runs_used": 0,
                }
            )
        else:
            record["blocked"] = "unexpected account operation"
            route.abort("blockedbyclient")

    def extra_cases(self) -> list:
        cases = []
        for path in ("/today", "/create"):
            for label, method in [
                ("isolation", self.isolation),
                ("conflict", self.conflict),
                ("409-race", self.save_race),
            ]:
                cases.append(
                    (
                        f"account-{path[1:]}-{label}",
                        390,
                        lambda p, path=path, method=method: method(p, path),
                        True,
                    )
                )
        cases.append(("account-editor-merge", 1440, self.editor_merge, True))
        return cases

    @staticmethod
    def namespace(path: str) -> str:
        return "daily" if path == "/today" else "creator"

    @staticmethod
    def hook(path: str) -> str:
        return "#postHook" if path == "/today" else "#headline"

    def local(self, page: Page, path: str) -> dict:
        key = f"muse-editor-v1:{self.namespace(path)}:account:{self.owner}"
        return page.evaluate("key => JSON.parse(localStorage.getItem(key))", key)

    def remote_copy(self, document: dict, path: str, text: str) -> dict:
        result = deepcopy(document)
        if path == "/create":
            result["headline"] = text
        else:
            key = f"{result['channel']}:{result['selected']}:{result['format']}"
            result["edits"][key]["hook"] = text
        return result

    def status(self, page: Page, text: str) -> None:
        expect(page.locator("#draftStatus")).to_contain_text(text)

    def open_draft_more(self, page: Page) -> None:
        menu = page.locator("#draftMoreMenu")
        if menu.count() and not menu.evaluate("el => el.open"):
            page.locator("#draftMoreSummary").click()

    def save(self, page: Page) -> None:
        page.locator("#saveAccountDraft").click()
        self.status(page, "Saved to your account")

    def switch_owner(self, page: Page, owner: str) -> None:
        self.owner = owner
        # Real UI refresh; no artificial account-change event or storage mutation.
        page.locator(".ma-account-button").click()
        with page.expect_navigation(wait_until="networkidle"):
            page.locator(".ma-refresh").click()
        expect(page.locator("main")).to_be_visible()
        page.wait_for_function("window.museAccount.getSnapshot().user?.id === " + json.dumps(owner))

    def isolation(self, page: Page, path: str) -> None:
        self.owner = "qa-a"
        self.setup(page, path)
        self.save(page)
        a_cloud = deepcopy(self.workspaces["qa-a"])
        a_local = self.local(page, path)
        menu_btn = page.locator("header.ms-topbar .ms-menu-btn")
        if (
            menu_btn.count()
            and menu_btn.is_visible()
            and menu_btn.get_attribute("aria-expanded") != "true"
        ):
            menu_btn.click()
        with page.expect_navigation(wait_until="networkidle"):
            page.locator(".ma-signout").click()
        expect(page.locator(self.hook(path))).not_to_have_value(HOOK)
        assert not self.owner
        assert not page.evaluate(
            "Object.keys(localStorage).filter(k=>k.endsWith(':guest'))"
            ".some(k=>(localStorage.getItem(k)||'').includes('QA 742'))"
        ), "Private draft leaked to guest storage"
        self.switch_owner(page, "qa-b")
        # Owner-scoped seller-memory fixture discrimination & mismatch rejection
        mem_probe = page.evaluate(
            """async () => {
                const okGet = await fetch('/api/v1/seller-memory', {
                    headers: { 'X-Muse-Owner': 'qa-b' }
                });
                const okBody = await okGet.json();
                const badGet = await fetch('/api/v1/seller-memory', {
                    headers: { 'X-Muse-Owner': 'qa-a' }
                });
                const okRec = await fetch('/api/v1/seller-memory/recommend', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': 'qa-b' },
                    body: JSON.stringify({ business_name: 'Qa B Ceramics' })
                });
                const okRecBody = await okRec.json();
                const badRec = await fetch('/api/v1/seller-memory/recommend', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': 'qa-a' },
                    body: JSON.stringify({ business_name: 'Qa A Studio' })
                });
                return {
                    okGetStatus: okGet.status,
                    okBody,
                    badGetStatus: badGet.status,
                    okRecStatus: okRec.status,
                    okRecBody,
                    badRecStatus: badRec.status
                };
            }"""
        )
        assert mem_probe["okGetStatus"] == 200
        assert mem_probe["okBody"]["owner_id"] == "qa-b"
        assert mem_probe["okBody"]["business_name"] == "Qa B Ceramics"
        assert "Qa A" not in json.dumps(mem_probe["okBody"])
        assert "Sarabjit" not in json.dumps(mem_probe["okBody"])
        assert mem_probe["badGetStatus"] == 409
        assert mem_probe["okRecStatus"] == 200
        assert mem_probe["okRecBody"]["owner_id"] == "qa-b"
        assert mem_probe["badRecStatus"] == 409
        expect(page.locator(self.hook(path))).not_to_have_value(HOOK)
        self.open_draft_more(page)
        page.locator("#loadAccountDraft").click()
        self.status(page, "No account draft")
        page.locator("#postHook" if path == "/today" else "#productName").fill("B private draft")
        self.save(page)
        assert "QA 742" not in json.dumps(self.workspaces["qa-b"]), (
            "A content transferred into B workspace"
        )
        assert self.workspaces["qa-a"] == a_cloud, "Switching account altered A cloud draft"
        self.switch_owner(page, "qa-a")
        expect(page.locator(self.hook(path))).to_have_value(HOOK)
        assert self.local(page, path) == a_local, "A device draft changed across account switch"
        self.open_draft_more(page)
        page.locator("#loadAccountDraft").click()
        self.status(page, "Account draft loaded")
        expect(page.locator(self.hook(path))).to_have_value(HOOK)

    def conflict(self, page: Page, path: str) -> None:
        self.owner = "qa-a"
        self.setup(page, path)
        local = self.local(page, path)
        namespace = self.namespace(path)
        remote = self.remote_copy(local, path, "Remote first revision")
        sibling = {"schema": 1, "sentinel": "other-editor-must-survive"}
        other = "creator" if namespace == "daily" else "daily"
        document = {"documents": {namespace: remote, other: sibling}, "unknown": {"keep": 42}}
        self.workspaces[self.owner] = {"version": 7, "document": deepcopy(document)}
        page.locator("#saveAccountDraft").click()
        self.status(page, "A different account draft exists")
        expect(page.locator("#replaceAccountDraft")).to_be_visible()
        assert not self.writes, "Conflict silently overwrote the server"
        expect(page.locator(self.hook(path))).to_have_value(HOOK)
        self.open_draft_more(page)
        backup = json.loads(
            self.download(page, "#downloadDraft", "local-before-conflict.json").read_text()
        )
        assert backup == local
        # Replacement consent must be tied to the revision the user saw.
        newer = self.remote_copy(local, path, "Remote second revision")
        document["documents"][namespace] = newer
        self.workspaces[self.owner] = {"version": 8, "document": deepcopy(document)}
        page.locator("#replaceAccountDraft").click()
        self.status(page, "A different account draft exists")
        assert not self.writes, "Replacement overwrote a newer unseen revision"
        self.open_draft_more(page)
        page.locator("#loadAccountDraft").click()
        self.status(page, "Account draft loaded")
        expect(page.locator(self.hook(path))).to_have_value("Remote second revision")
        self.open_draft_more(page)
        page.locator("#recoverDraft").click()
        expect(page.locator(self.hook(path))).to_have_value(HOOK)
        self.save(page)
        saved = self.workspaces[self.owner]["document"]
        assert saved["documents"][namespace] == local
        assert saved["documents"][other] == sibling and saved["unknown"] == {"keep": 42}
        assert self.writes[-1]["expected_version"] == 8

    def save_race(self, page: Page, path: str) -> None:
        self.owner = "qa-a"
        self.setup(page, path)
        self.save(page)
        namespace = self.namespace(path)
        original = deepcopy(self.workspaces[self.owner]["document"])
        remote = self.remote_copy(original["documents"][namespace], path, "Concurrent device wins")
        self.race = {"documents": {namespace: remote}, "unrelated": "retain-me"}
        page.locator(self.hook(path)).fill("Unsaved after race")
        local = self.local(page, path)
        page.locator("#saveAccountDraft").click()
        self.status(page, "Save conflict: another device saved first")
        expect(page.locator(self.hook(path))).to_have_value("Unsaved after race")
        expect(page.locator("#replaceAccountDraft")).not_to_be_visible()
        assert self.workspaces[self.owner]["document"]["documents"][namespace] == remote
        assert len(self.writes) == 2, "409 retried a write automatically"
        assert self.writes[-1]["expected_version"] == 1
        self.open_draft_more(page)
        backup = json.loads(
            self.download(page, "#downloadDraft", "local-after-409.json").read_text()
        )
        assert backup == local
        page.locator("#saveAccountDraft").click()
        self.status(page, "A different account draft exists")
        assert len(self.writes) == 2
        page.locator("#replaceAccountDraft").click()
        self.status(page, "Saved to your account")
        assert self.writes[-1]["expected_version"] == 2
        assert self.workspaces[self.owner]["document"]["documents"][namespace] == local
        assert self.workspaces[self.owner]["document"]["unrelated"] == "retain-me"

    def editor_merge(self, page: Page) -> None:
        self.owner = "qa-a"
        self.setup(page, "/today")
        self.save(page)
        daily = deepcopy(self.workspaces[self.owner]["document"]["documents"]["daily"])
        self.setup(page, "/create")
        self.save(page)
        saved = self.workspaces[self.owner]["document"]
        assert saved["documents"]["daily"] == daily
        assert saved["documents"]["creator"]["headline"] == HOOK
        assert [w["expected_version"] for w in self.writes] == [0, 1]
        # Separate browser context with empty device storage: account-load contract.
        fresh = page.context.browser.new_context(service_workers="block")
        fresh.route("**/*", self.route)
        try:
            device = fresh.new_page()
            for path in ("/today", "/create"):
                self.goto(device, path)
                expect(device.locator(self.hook(path))).not_to_have_value(HOOK)
                self.open_draft_more(device)
                device.locator("#loadAccountDraft").click()
                self.status(device, "Account draft loaded")
                expect(device.locator(self.hook(path))).to_have_value(HOOK)
                expect(
                    device.locator("#postCaption" if path == "/today" else "#caption")
                ).to_have_value(CAPTION)
                device.screenshot(path=str(self.case_dir / f"fresh-{path[1:]}.png"), full_page=True)
            assert len(self.writes) == 2, "Loading on another device wrote a workspace"
        finally:
            fresh.close()


if __name__ == "__main__":
    raise SystemExit(main(AccountAudit))
