"""Actual migrated local PGlite, fake Auth/storage/Stripe, and sanitized operator CLI tests."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from scripts import delete_account as deletion
from src.config import Settings, get_operator_settings

ROOT = Path(__file__).resolve().parents[1]
A = "11111111-1111-4111-8111-111111111111"
B = "22222222-2222-4222-8222-222222222222"
EMAIL = "a@fixture.invalid"


class PG:
    def __init__(self) -> None:
        self.process = subprocess.Popen(
            ["node", str(ROOT / "tests/account_deletion_sql.mjs")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.lock = threading.Lock()
        self.call("seed")

    def call(self, action: str, **fields: Any) -> Any:
        with self.lock:
            self.process.stdin.write(json.dumps({"action": action, **fields}) + "\n")
            self.process.stdin.flush()
            line = self.process.stdout.readline()
        assert line, "Local PGlite bridge stopped"
        value = json.loads(line)
        if not value["ok"]:
            raise RuntimeError(value["message"])
        return value["result"]

    def close(self) -> None:
        self.process.stdin.close()
        self.process.wait(timeout=15)
        assert self.process.returncode == 0


class FakeBackend:
    def __init__(self, pg: PG) -> None:
        self.pg = pg
        self.objects = {
            f"{A}/one.png": b"aaa",
            f"{A}/nested/two.png": b"bb",
            f"{B}/one.png": b"other",
        }
        self.writes: list[str] = []
        self.stripe_calls: list[str] = []
        self.statuses = ["canceled"]
        self.owner_statuses: list[str] = []
        self.fail_media = False
        self.fail_after_auth = False

    async def user(self, user_id: str | None, email: str | None) -> dict[str, Any] | None:
        rows = self.pg.call(
            "query",
            sql="select id,email from auth.users where id=$1"
            if user_id
            else "select id,email from auth.users where email=$1",
            params=[user_id or email],
        )
        return rows[0] if rows else None

    async def inventory(
        self, user_id: str, email_hash: str | None, apply: bool
    ) -> deletion.Inventory:
        raw = self.pg.call(
            "rpc",
            user_id=user_id,
            email_hash=email_hash,
            tables=sorted(deletion.TABLE_POLICIES),
            apply=apply,
        )
        if not raw.get("allowed"):
            raise deletion.DeletionError("Unhandled schema")
        if apply:
            self.writes.append("database")
        return deletion.Inventory.model_validate(raw)

    async def email_owner(self, email_hash: str) -> str | None:
        rows = self.pg.call("query", sql="select id,email from auth.users")
        return next(
            (row["id"] for row in rows if deletion.identity_hash(row["email"]) == email_hash), None
        )

    async def account_subscriptions(self, user_id: str) -> list[str]:
        return self.owner_statuses

    async def subscriptions(self, customer: str) -> list[str]:
        self.stripe_calls.append(customer)
        return self.statuses

    async def media(self, user_id: str) -> list[deletion.MediaObject]:
        return [
            deletion.MediaObject(name=name, size=len(data))
            for name, data in self.objects.items()
            if name.startswith(user_id + "/")
        ]

    async def ban(self, user_id: str) -> None:
        self.writes.append("ban")

    async def delete_media(self, names: list[str]) -> None:
        self.writes.append("media")
        if self.fail_media:
            raise deletion.DeletionError("Fake storage unavailable")
        for name in names:
            self.objects.pop(name, None)

    async def delete_auth(self, user_id: str) -> None:
        self.writes.append("auth")
        self.pg.call("query", sql="delete from auth.users where id=$1", params=[user_id])
        if self.fail_after_auth:
            raise deletion.DeletionError("Fake acknowledgement lost")


@pytest.fixture
def backend() -> Any:
    base = os.environ.get("BILLING_PGLITE_DIR", "")
    if not shutil.which("node") or not Path(base, "dist/index.js").is_file():
        pytest.skip("Set BILLING_PGLITE_DIR for local PGlite")
    pg = PG()
    yield FakeBackend(pg)
    pg.close()


def args(tmp_path: Path, *extra: str) -> Any:
    return deletion.parser().parse_args(["--user-id", A, "--receipt-dir", str(tmp_path), *extra])


def receipt_path(tmp_path: Path) -> Path:
    return next(tmp_path.glob("deletion-*.json"))


def receipts(tmp_path: Path) -> list[dict[str, Any]]:
    return [json.loads(path.read_text()) for path in tmp_path.glob("deletion-*.json")]


@pytest.mark.asyncio
async def test_dry_run_is_immutable_counts_all_data_and_redacts_receipt(
    backend: FakeBackend, tmp_path: Path
) -> None:
    before = backend.pg.call("snapshot")
    media = backend.objects.copy()
    receipt = await deletion.execute(args(tmp_path), backend)
    assert backend.pg.call("snapshot") == before and backend.objects == media
    assert backend.writes == []
    assert receipt["mode"] == "dry_run"
    assert receipt["counts"]["stored_media_objects"] == 2
    assert receipt["counts"]["stored_media_bytes"] == 5
    assert all(receipt["counts"][name] == 1 for name in deletion.DELETE_TABLES)
    assert set(receipt["kept"]) == deletion.KEEP_TABLES
    encoded = json.dumps(receipts(tmp_path))
    assert EMAIL not in encoded and A not in encoded and B not in encoded
    path = receipt_path(tmp_path)
    assert deletion.identity_hash(A) in path.name
    assert path.stat().st_mode & 0o777 == 0o600


@pytest.mark.asyncio
async def test_apply_deletes_every_item_keeps_billing_and_other_owner(
    backend: FakeBackend, tmp_path: Path
) -> None:
    before = backend.pg.call("snapshot")
    receipt = await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    after = backend.pg.call("snapshot")
    assert receipt["status"] == "completed"
    assert backend.writes == ["ban", "database", "media", "auth"]
    assert backend.objects == {f"{B}/one.png": b"other"}
    assert [row["id"] for row in after["auth.users"]] == [B]
    for table in deletion.DELETE_TABLES:
        rows = after[table]
        assert len(rows) == 1, table
        if table == "muse_private.provider_reservations":
            other_ops = {r["id"] for r in after["muse_private.operations"]}
            assert rows[0]["operation_id"] in other_ops
        elif table == "muse_private.digest_subscribers":
            assert rows[0]["email"] == "b@fixture.invalid"
        elif table in {
            "muse_private.public_work_reservations",
            "muse_private.email_code_attempts",
        }:
            assert rows[0]["address_hash"] == deletion.identity_hash("b@fixture.invalid")
        else:
            assert rows[0].get("user_id", rows[0].get("account_id")) == B
    for table in deletion.KEEP_TABLES:
        assert len(after[table]) == len(before[table]) == 2
        for row in after[table]:
            if row.get("user_id") is None and "user_id" in row:
                assert row["deleted_owner_hash"] == deletion.identity_hash(A)
            if row.get("user_id") == B:
                assert row in before[table]
    assert after["muse_private.credit_pool"] == before["muse_private.credit_pool"]
    budget = after["muse_private.workspace_storage_budget"][0]
    assert budget["workspace_count"] == 1
    assert (
        budget["payload_bytes"]
        < before["muse_private.workspace_storage_budget"][0]["payload_bytes"]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["active", "past_due", "trialing", "unknown"])
async def test_stripe_active_or_unsettled_refuses_before_mutation(
    backend: FakeBackend, tmp_path: Path, status: str
) -> None:
    backend.statuses = [status]
    before = backend.pg.call("snapshot")
    with pytest.raises(deletion.DeletionError, match="Cancel"):
        await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    assert backend.writes == [] and backend.pg.call("snapshot") == before


@pytest.mark.asyncio
@pytest.mark.parametrize("confirmation", [[], ["--confirm", B]])
async def test_apply_requires_matching_confirmation(
    backend: FakeBackend, tmp_path: Path, confirmation: list[str]
) -> None:
    with pytest.raises(deletion.DeletionError, match="confirm|Confirmation"):
        await deletion.execute(args(tmp_path, "--apply", *confirmation), backend)
    assert backend.writes == []


@pytest.mark.asyncio
async def test_idempotent_second_run_uses_receipt_identity(
    backend: FakeBackend, tmp_path: Path
) -> None:
    await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    before = backend.pg.call("snapshot")
    result = await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    assert result["status"] == "completed" and not any(result["counts"].values())
    assert backend.pg.call("snapshot") == before
    assert (
        backend.stripe_calls == ["cus_a"] * 4
    )  # retained pseudonymous linkage survives Auth removal


@pytest.mark.asyncio
async def test_partial_storage_failure_retries_without_losing_billing_checks(
    backend: FakeBackend, tmp_path: Path
) -> None:
    backend.fail_media = True
    with pytest.raises(deletion.DeletionError, match="storage"):
        await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    assert receipts(tmp_path)[0]["status"] == "incomplete"
    assert await backend.user(A, None)
    backend.fail_media = False
    receipt = await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    assert receipt["status"] == "completed"
    assert backend.stripe_calls == ["cus_a"] * 3
    assert backend.objects == {f"{B}/one.png": b"other"}


@pytest.mark.asyncio
async def test_auth_deleted_but_lost_acknowledgement_resumes(
    backend: FakeBackend, tmp_path: Path
) -> None:
    backend.fail_after_auth = True
    with pytest.raises(deletion.DeletionError, match="acknowledgement"):
        await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    assert await backend.user(A, None) is None
    backend.fail_after_auth = False
    assert (await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend))[
        "status"
    ] == "completed"


@pytest.mark.asyncio
async def test_email_lookup_and_mismatched_identity(backend: FakeBackend, tmp_path: Path) -> None:
    options = deletion.parser().parse_args(
        ["--email", EMAIL.upper(), "--receipt-dir", str(tmp_path)]
    )
    assert (await deletion.execute(options, backend))["counts"]["auth_user"] == 1
    with pytest.raises(deletion.DeletionError, match="do not match"):
        await deletion.execute(
            args(tmp_path, "--email", "b@fixture.invalid", "--apply", "--confirm", A), backend
        )
    assert backend.writes == []


@pytest.mark.asyncio
async def test_local_active_mirror_or_claimed_job_refuses(
    backend: FakeBackend, tmp_path: Path
) -> None:
    for sql in [
        "update muse_private.billing_subscriptions set status='active' where user_id=$1",
        "update muse_private.watchlist_schedule "
        "set claimed_until=now()+interval '5 minutes' where user_id=$1",
    ]:
        backend.pg.call("query", sql=sql, params=[A])
        with pytest.raises(deletion.DeletionError, match="Cancel"):
            await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    assert backend.writes == []


def test_schema_coverage_includes_every_table_and_storage_prefix() -> None:
    assert_schema_coverage(ROOT / "supabase")


def assert_schema_coverage(directory: Path) -> None:
    files = [directory / "muse_schema.sql", *sorted((directory / "migrations").glob("*.sql"))]
    source = "\n".join(p.read_text() for p in files if "rollback" not in p.name)
    ddl = re.sub(r"--[^\n]*", "", source)
    names = re.findall(
        r"create\s+(?:unlogged\s+)?table\s+(?:if\s+not\s+exists\s+)?"
        r'((?:"?[\w]+"?\.)?"?[\w]+"?)',
        ddl,
        re.I,
    )
    tables = {
        name.replace('"', "") if "." in name else "public." + name.replace('"', "")
        for name in names
    }
    assert tables == set(deletion.TABLE_POLICIES), (
        f"Unclassified/missing tables: {tables ^ set(deletion.TABLE_POLICIES)}"
    )
    bucket_statements = re.findall(r"insert\s+into\s+storage\.buckets[^;]+;", ddl, re.I)
    buckets = {
        name
        for statement in bucket_statements
        for name in re.findall(r"values\s*\(\s*'([^']+)'", statement, re.I)
    }
    assert buckets == set(deletion.STORAGE_POLICIES), "Unclassified storage bucket/prefix"
    # Existing owner-prefix contract in media_storage.sql; flag any future alternate owner layout.
    layouts = set(re.findall(r"([\w/-]*<(?:user_id|owner_id|account_id)>/)", source))
    assert layouts == {"<user_id>/"}, "Unclassified owner storage prefix"
    cleanup = (directory / "migrations/account_deletion.sql").read_text()
    for table in deletion.DELETE_TABLES:
        assert cleanup.count("'" + table + "'") >= 2, f"Missing inventory/delete handler: {table}"


def test_new_per_user_table_and_storage_prefix_fail_coverage(tmp_path: Path) -> None:
    target = tmp_path / "supabase"
    shutil.copytree(ROOT / "supabase", target)
    extra = target / "migrations/future_owner.sql"
    extra.write_text('create table public."future_owner"(owner_id uuid);\n')
    with pytest.raises(AssertionError, match="Unclassified"):
        assert_schema_coverage(target)
    extra.write_text("-- stored at archive/<user_id>/<asset>.png\n")
    with pytest.raises(AssertionError, match="prefix"):
        assert_schema_coverage(target)


def test_sql_roles_unknown_schema_and_rollback(backend: FakeBackend) -> None:
    pg = backend.pg
    for role in ["anon", "authenticated"]:
        with pytest.raises(RuntimeError, match="permission denied"):
            pg.call(
                "exec",
                sql=(
                    f"begin;set local role {role};"
                    f"select public.muse_account_deletion('{A}',null,array[]::text[],false);"
                ),
            )
        pg.call("exec", sql="rollback")
    pg.call("exec", sql="create table muse_private.future_owner(user_id uuid)")
    before = pg.call("snapshot")
    result = pg.call(
        "rpc",
        user_id=A,
        email_hash=deletion.identity_hash(EMAIL),
        tables=list(deletion.TABLE_POLICIES),
        apply=True,
    )
    assert result["code"] == "unhandled_schema" and pg.call("snapshot") == before
    pg.call("exec", sql="drop table muse_private.future_owner")
    assert pg.call("rollback")
    pg.call("reapply")
    pg.call(
        "rpc",
        user_id=A,
        email_hash=deletion.identity_hash(EMAIL),
        tables=list(deletion.TABLE_POLICIES),
        apply=True,
    )
    with pytest.raises(RuntimeError, match="Retained billing"):
        pg.call("rollback")
    assert len(pg.call("query", sql="select * from muse_private.billing_payments")) == 2


@pytest.mark.asyncio
async def test_cli_outputs_only_counts_and_never_loads_dotenv(
    backend: FakeBackend, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setattr(deletion, "OperatorBackend", lambda settings, http: backend)
    monkeypatch.setattr("src.config.load_dotenv", lambda *a, **k: pytest.fail("dotenv was opened"))
    assert await deletion.main(["--email", EMAIL, "--receipt-dir", str(tmp_path)]) == 0
    output = capsys.readouterr()
    assert EMAIL not in output.out and A not in output.out
    assert json.loads(output.out)["counts"]["auth_user"] == 1
    assert isinstance(get_operator_settings(), Settings)


@pytest.mark.asyncio
@respx.mock
async def test_operator_adapters_use_paginated_reads_and_sanitize_failures() -> None:
    settings = Settings(
        supabase_url="https://fixture.invalid",
        supabase_secret_key="fixture-secret",
        stripe_secret_key="fixture-stripe",
    )
    async with httpx.AsyncClient() as http:
        backend = deletion.OperatorBackend(settings, http)
        stripe = respx.get("https://api.stripe.com/v1/subscriptions").mock(
            side_effect=[
                httpx.Response(
                    200,
                    json={"data": [{"id": "sub_page1", "status": "canceled"}], "has_more": True},
                ),
                httpx.Response(
                    200, json={"data": [{"id": "sub_page2", "status": "active"}], "has_more": False}
                ),
            ]
        )
        assert await backend.subscriptions("cus_fixture") == ["canceled", "active"]
        assert stripe.calls[1].request.url.params["starting_after"] == "sub_page1"
        assert all(call.request.method == "GET" for call in stripe.calls)
        respx.get(f"https://fixture.invalid/auth/v1/admin/users/{A}").respond(404)
        assert await backend.user(A, None) is None
        respx.post("https://fixture.invalid/rest/v1/rpc/muse_account_deletion").respond(
            404, json={"secret": EMAIL}
        )
        with pytest.raises(deletion.DeletionError) as error:
            await backend.inventory(A, deletion.identity_hash(EMAIL), False)
        assert EMAIL not in str(error.value)
        respx.post("https://fixture.invalid/storage/v1/object/list/muse-media").respond(
            200, json=[{"name": "one.png", "id": "object", "metadata": {"size": 5}}]
        )
        assert (await backend.media(A))[0].name == A + "/one.png"


@pytest.mark.asyncio
@respx.mock
async def test_real_operator_adapter_apply_through_fake_http(
    backend: FakeBackend, tmp_path: Path
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        payload = json.loads(request.content) if request.content else {}
        if path == "/auth/v1/admin/users/" + A:
            if method == "GET":
                rows = backend.pg.call(
                    "query", sql="select id,email from auth.users where id=$1", params=[A]
                )
                return httpx.Response(200, json=rows[0]) if rows else httpx.Response(404)
            if method == "PUT":
                assert payload == {"ban_duration": "876000h"}
                backend.writes.append("ban")
                return httpx.Response(200, json={})
            if method == "DELETE":
                backend.pg.call("query", sql="delete from auth.users where id=$1", params=[A])
                backend.writes.append("auth")
                return httpx.Response(200, json={})
        if path == "/rest/v1/rpc/muse_account_deletion" and method == "POST":
            value = backend.pg.call(
                "rpc",
                user_id=payload["p_user_id"],
                email_hash=payload["p_email_hash"],
                tables=payload["p_expected_tables"],
                apply=payload["p_apply"],
            )
            return httpx.Response(200, json=value)
        if path == "/v1/subscriptions" and method == "GET":
            return httpx.Response(
                200, json={"data": [{"id": "sub_a", "status": "canceled"}], "has_more": False}
            )
        if path == "/storage/v1/object/list/muse-media" and method == "POST":
            prefix = payload["prefix"] + "/"
            children = []
            for name, data in backend.objects.items():
                if name.startswith(prefix):
                    rest = name.removeprefix(prefix)
                    if "/" in rest:
                        children.append({"name": rest.split("/")[0], "id": None})
                    else:
                        children.append(
                            {"name": rest, "id": "fixture", "metadata": {"size": len(data)}}
                        )
            return httpx.Response(200, json=children)
        if path == "/storage/v1/object/muse-media" and method == "DELETE":
            for name in payload["prefixes"]:
                assert name.startswith(A + "/")
                backend.objects.pop(name, None)
            backend.writes.append("media")
            return httpx.Response(200, json={})
        pytest.fail("Unexpected operator HTTP method/path")

    respx.route().mock(side_effect=handler)
    settings = Settings(supabase_url="https://fixture.invalid", supabase_secret_key="fixture")
    settings.stripe_secret_key = "fixture"
    async with httpx.AsyncClient() as http:
        real = deletion.OperatorBackend(settings, http)
        receipt = await deletion.execute(args(tmp_path, "--apply", "--confirm", A), real)
    assert receipt["status"] == "completed" and receipt["counts"]["stored_media_bytes"] == 5
    assert backend.objects == {f"{B}/one.png": b"other"}
    assert len(backend.pg.call("query", sql="select * from muse_private.billing_payments")) == 2


def test_invalid_arguments_do_not_echo_identity(capsys: Any) -> None:
    with pytest.raises(SystemExit):
        deletion.parser().parse_args(["--unknown-option", EMAIL])
    assert EMAIL not in capsys.readouterr().err


@pytest.mark.asyncio
async def test_blocked_dry_run_still_prints_inventory_without_mutation(
    backend: FakeBackend, tmp_path: Path
) -> None:
    backend.statuses = ["active"]
    receipt = await deletion.execute(args(tmp_path), backend)
    assert receipt["status"] == "blocked_dry_run" and "Cancel" in receipt["blocked_reason"]
    assert receipt["counts"]["stored_media_objects"] == 2
    assert backend.writes == []


@pytest.mark.asyncio
@respx.mock
async def test_auth_and_media_pagination_are_complete() -> None:
    settings = Settings(supabase_url="https://fixture.invalid", supabase_secret_key="fixture")
    async with httpx.AsyncClient() as http:
        backend = deletion.OperatorBackend(settings, http)
        users = [{"id": str(n), "email": "other@fixture.invalid"} for n in range(1000)]
        auth = respx.get("https://fixture.invalid/auth/v1/admin/users").mock(
            side_effect=[
                httpx.Response(200, json={"users": users}),
                httpx.Response(200, json={"users": [{"id": A, "email": EMAIL}]}),
            ]
        )
        assert (await backend.user(None, EMAIL))["id"] == A
        assert auth.calls[1].request.url.params["page"] == "2"
        objects = [
            {"name": f"{n:03}.png", "id": str(n), "metadata": {"size": n}} for n in range(100)
        ]
        listing = respx.post("https://fixture.invalid/storage/v1/object/list/muse-media").mock(
            side_effect=[
                httpx.Response(200, json=objects),
                httpx.Response(
                    200, json=[{"name": "last.png", "id": "last", "metadata": {"size": 7}}]
                ),
            ]
        )
        media = await backend.media(A)
        assert len(media) == 101 and sum(o.size for o in media) == sum(range(100)) + 7
        assert json.loads(listing.calls[1].request.content)["offset"] == 100


@pytest.mark.asyncio
@respx.mock
async def test_operator_refuses_unknown_schema_and_incomplete_stripe_lookup() -> None:
    settings = Settings(
        supabase_url="https://fixture.invalid",
        supabase_secret_key="fixture",
        stripe_secret_key="fixture",
    )
    async with httpx.AsyncClient() as http:
        backend = deletion.OperatorBackend(settings, http)
        respx.post("https://fixture.invalid/rest/v1/rpc/muse_account_deletion").respond(
            200, json={"allowed": False, "code": "unhandled_schema"}
        )
        with pytest.raises(deletion.DeletionError, match="schema"):
            await backend.inventory(A, deletion.identity_hash(EMAIL), False)
        respx.get("https://api.stripe.com/v1/subscriptions").respond(
            200, json={"data": [], "has_more": True}
        )
        with pytest.raises(deletion.DeletionError, match="incomplete"):
            await backend.subscriptions("cus_fixture")


@pytest.mark.asyncio
async def test_optional_feature_tables_can_be_absent(backend: FakeBackend, tmp_path: Path) -> None:
    backend.pg.call(
        "exec",
        sql=(
            "drop table muse_private.watchlist_checks,muse_private.watchlist_schedule,"
            "muse_private.ad_account_connections,muse_private.research_cache,"
            "muse_private.public_work_reservations,muse_private.email_code_attempts cascade"
        ),
    )
    result = await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    assert result["status"] == "completed"
    assert result["counts"]["muse_private.watchlist_checks"] == 0


@pytest.mark.asyncio
async def test_unwritable_receipt_stops_before_account_changes(
    backend: FakeBackend, tmp_path: Path
) -> None:
    directory = tmp_path / "not-a-directory"
    directory.write_text("fixture")
    options = args(tmp_path, "--apply", "--confirm", A)
    options.receipt_dir = directory
    with pytest.raises(OSError):
        await deletion.execute(options, backend)
    assert backend.writes == []


@pytest.mark.asyncio
async def test_old_receipt_never_deletes_a_re_registered_owners_digest(
    backend: FakeBackend, tmp_path: Path
) -> None:
    await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    new_owner = "33333333-3333-4333-8333-333333333333"
    backend.pg.call("query", sql="insert into auth.users values($1,$2)", params=[new_owner, EMAIL])
    backend.pg.call(
        "query",
        sql="insert into muse_private.digest_subscribers(email,competitors) values($1,array['https://new.invalid'])",
        params=[EMAIL],
    )
    before = backend.pg.call("snapshot")
    with pytest.raises(deletion.DeletionError, match="different account"):
        await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    assert backend.pg.call("snapshot") == before


@pytest.mark.asyncio
async def test_unmirrored_active_stripe_subscription_refuses(
    backend: FakeBackend, tmp_path: Path
) -> None:
    backend.owner_statuses = ["active"]
    backend.pg.call(
        "exec",
        sql=(
            "delete from muse_private.billing_customers;"
            "update muse_private.entitlements set stripe_customer_id=null"
        ),
    )
    before = backend.pg.call("snapshot")
    with pytest.raises(deletion.DeletionError, match="Cancel"):
        await deletion.execute(args(tmp_path, "--apply", "--confirm", A), backend)
    assert backend.writes == [] and backend.pg.call("snapshot") == before


@pytest.mark.asyncio
@respx.mock
async def test_global_stripe_owner_scan_follows_all_pages_and_ignores_other_owners() -> None:
    settings = Settings(
        supabase_url="https://fixture.invalid",
        supabase_secret_key="fixture",
        stripe_secret_key="fixture",
    )
    route = respx.get("https://api.stripe.com/v1/subscriptions").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "data": [{"id": "sub_other", "status": "active", "metadata": {"user_id": B}}],
                    "has_more": True,
                },
            ),
            httpx.Response(
                200,
                json={
                    "data": [{"id": "sub_owner", "status": "past_due", "metadata": {"user_id": A}}],
                    "has_more": False,
                },
            ),
        ]
    )
    async with httpx.AsyncClient() as http:
        backend = deletion.OperatorBackend(settings, http)
        assert await backend.account_subscriptions(A) == ["past_due"]
    assert route.calls[1].request.url.params["starting_after"] == "sub_other"
    assert all(call.request.method == "GET" for call in route.calls)
