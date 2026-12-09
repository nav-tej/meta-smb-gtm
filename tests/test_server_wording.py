"""Guard authored seller error details, without policing prompts or saved source data."""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCOPED_FILES = (
    "src/api/accounts.py",
    "src/api/ad_accounts.py",
    "src/api/bids.py",
    "src/api/content_plan.py",
    "src/api/credits.py",
    "src/api/demo.py",
    "src/api/digest_email.py",
    "src/api/intel.py",
    "src/api/main.py",
    "src/api/onboarding.py",
    "src/api/research_targets.py",
    "src/services/accounts.py",
    "src/services/ad_connections.py",
    "src/services/competitor_checks.py",
    "src/services/content_plan.py",
    "src/services/daily_brief.py",
    "src/services/demo.py",
    "src/services/digest_email.py",
    "src/services/digest_preview.py",
    "src/services/product_reference.py",
    "src/services/research_targets.py",
    "src/services/scan_guard.py",
    "src/services/usage_meter.py",
)


def detail_literals(source: str) -> list[str]:
    """Follow local message assignments into detail fields and public error constructors.

    Dynamic seller input is deliberately not evaluated. Dictionary values are messages;
    dictionary keys (including legacy database wording) are input contracts.
    """
    tree = ast.parse(source)
    bindings: dict[str, list[ast.AST]] = {}
    sinks: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    bindings.setdefault(target.id, []).append(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value:
            bindings.setdefault(node.target.id, []).append(node.value)
        if isinstance(node, ast.keyword) and node.arg == "detail":
            sinks.append(node.value)
        elif isinstance(node, ast.Dict):
            sinks.extend(
                value
                for key, value in zip(node.keys, node.values, strict=True)
                if isinstance(key, ast.Constant) and key.value == "detail"
            )
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in {
                "HTTPException",
                "SupabaseError",
                "UsageLimitError",
                "AdConnectionError",
                "DigestError",
            }:
                sinks.extend(node.args[1:2])
            elif node.func.id in {"MetaAPIError", "ProductReferenceError", "SitemapError"}:
                sinks.extend(node.args[:1])
    # These handlers return a message alongside its HTTP status rather than raising it.
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in {"public_meta_error"}:
            sinks.extend(
                child.value.elts[1]
                for child in ast.walk(node)
                if isinstance(child, ast.Return)
                and isinstance(child.value, ast.Tuple)
                and len(child.value.elts) == 2
            )

    def strings(node: ast.AST, seen: frozenset[str] = frozenset()) -> list[str]:
        if isinstance(node, ast.Constant):
            return [node.value] if isinstance(node.value, str) else []
        if isinstance(node, ast.Name):
            if node.id in seen:
                return []
            return [
                s for value in bindings.get(node.id, []) for s in strings(value, seen | {node.id})
            ]
        if isinstance(node, ast.Dict):
            return [s for value in node.values for s in strings(value, seen)]
        if isinstance(node, ast.JoinedStr):
            return [
                "".join(
                    value.value if isinstance(value, ast.Constant) else "{input}"
                    for value in node.values
                )
            ]
        if isinstance(node, ast.Subscript):
            return strings(node.value, seen)
        if isinstance(node, ast.Call):
            # dict.get(code, fallback), str(error), and simple wrappers.
            values = list(node.args)
            if isinstance(node.func, ast.Attribute):
                values.append(node.func.value)
            return [s for value in values for s in strings(value, seen)]
        return [s for child in ast.iter_child_nodes(node) for s in strings(child, seen)]

    return [text for sink in sinks for text in strings(sink)]


@pytest.mark.parametrize("path", SCOPED_FILES)
def test_seller_facing_details_use_plain_wording(path: str) -> None:
    bad = [
        text
        for text in detail_literals((ROOT / path).read_text())
        if text.lstrip().startswith("Muse") or "—" in text
    ]
    assert not bad, f"{path}: seller-facing detail wording regressed: {bad}"


def test_detail_guard_distinguishes_copy_from_data() -> None:
    source = """
PROMPT = "Muse Spark — return structured data"
SAVED = {"headline": "Muse — quoted competitor title"}
MESSAGES = {"Muse legacy input": "We could not finish. Try again."}
BAD = "Muse couldn't finish."
raise HTTPException(503, BAD)
raise HTTPException(503, detail=f"Try later — {user_input}")
return {"detail": MESSAGES[code]}
"""
    details = detail_literals(source)
    assert "Muse couldn't finish." in details
    assert "Try later — {input}" in details
    assert "We could not finish. Try again." in details
    assert not any(
        "structured data" in text or "competitor title" in text or "legacy input" in text
        for text in details
    )


@pytest.mark.parametrize(
    ("legacy", "expected"),
    [
        (
            "Live Muse is paused. Saved drafts still work.",
            "Live AI is paused. Saved drafts still work.",
        ),
        (
            "Your 3 free Muse runs are used. Pick a plan for more runs.",
            "Your 3 free runs are used. Pick a plan for more runs.",
        ),
        ("Your earlier Muse request is still running.", "Your earlier request is still running."),
        ("Confirm your email to use live Muse.", "Confirm your email to use live AI."),
        (
            "Create an account and sign in to use live Muse.",
            "Create an account and sign in to use live AI.",
        ),
    ],
)
@pytest.mark.asyncio
async def test_legacy_database_message_keeps_specific_reason(
    monkeypatch: pytest.MonkeyPatch,
    legacy: str,
    expected: str,
) -> None:
    from src.clients import supabase
    from src.services import usage_meter

    async def rpc(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return {"allowed": False, "status_code": 403, "message": legacy}

    monkeypatch.setattr(supabase, "get_supabase_client", lambda: SimpleNamespace(rpc=rpc))
    with pytest.raises(usage_meter.UsageLimitError) as error:
        await usage_meter._rpc("fixture", {})
    assert error.value.status_code == 403
    assert error.value.detail == expected
