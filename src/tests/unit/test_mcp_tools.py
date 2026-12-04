"""Herramientas MCP de cuentas, dashboard, suscripciones e ingresos: ruta y lo que mandan."""

from typing import cast

import pytest
from mcp.server.mcpserver import Context

from presentation.mcp import server

ACCOUNT = "0b8f2c1e-5d6a-4e7b-8c9d-1a2b3c4d5e6f"
SUBSCRIPTION = "7d3f6a52-3c1e-4f1b-9a51-0c2c8f0e9b11"
INCOME = "5e6f7a8b-9c0d-4e1f-a2b3-c4d5e6f7a8b9"
# Las tools solo pasan el contexto a `get_api_key`, que la prueba reemplaza.
CTX = cast(Context, None)


@pytest.fixture
def calls(monkeypatch):
    sent: list[tuple[str, str, dict]] = []

    async def fake_request(method, path, api_key, **kwargs):
        sent.append((method, path, kwargs))
        return "ok"

    monkeypatch.setattr(server, "request_api", fake_request)
    monkeypatch.setattr(server, "get_api_key", lambda ctx: "moon_key")
    return sent


@pytest.mark.unit
@pytest.mark.asyncio
class TestNewTools:
    async def test_monthly_summary_reads_the_mobile_dashboard(self, calls):
        await server.get_monthly_summary(CTX)
        assert [(m, p) for m, p, _ in calls] == [("GET", "/dashboard/mobile")]

    async def test_get_income(self, calls):
        await server.get_income(CTX, income_uuid=INCOME)
        assert [(m, p) for m, p, _ in calls] == [("GET", f"/incomes/{INCOME}/")]

    async def test_subscription_last_charge(self, calls):
        await server.get_subscription_last_charge(CTX, subscription_uuid=SUBSCRIPTION)
        assert [(m, p) for m, p, _ in calls] == [
            ("GET", f"/subscription/{SUBSCRIPTION}/transactions/")
        ]

    @pytest.mark.parametrize(
        "tool, field",
        [
            (server.get_income, "income_uuid"),
            (server.get_subscription_last_charge, "subscription_uuid"),
        ],
    )
    async def test_invalid_uuid_does_not_call_the_api(self, calls, tool, field):
        result = await tool(CTX, "nope")
        assert field in result and calls == []

    async def test_list_accounts_can_hide_inactive(self, calls):
        await server.list_accounts(CTX, only_active=True)
        [(_, path, kwargs)] = calls
        assert path == "/account"
        assert kwargs["params"] == {"only_active": True, "limit": 50, "offset": 0}


@pytest.mark.unit
@pytest.mark.asyncio
class TestUpdateAccountCardSettings:
    async def test_sends_the_four_settings_together(self, calls):
        await server.update_account(
            CTX,
            account_uuid=ACCOUNT,
            name="Oro",
            billing_cycle_day=15,
            payment_due_day=5,
            credit_limit=50000,
            minimum_payment_percentage=5,
        )
        [(method, path, kwargs)] = calls
        assert (method, path) == ("PATCH", f"/account/{ACCOUNT}/")
        assert kwargs["json"] == {
            "name": "Oro",
            "credit_card_settings": {
                "billing_cycle_day": 15,
                "payment_due_day": 5,
                "credit_limit": 50000,
                "minimum_payment_percentage": 5,
            },
        }

    async def test_partial_settings_are_rejected_before_calling(self, calls):
        result = await server.update_account(
            CTX, account_uuid=ACCOUNT, credit_limit=80000
        )
        assert "billing_cycle_day" in result and "credit_limit" not in result
        assert calls == []

    async def test_without_settings_only_the_given_fields(self, calls):
        await server.update_account(CTX, account_uuid=ACCOUNT, name="Nómina")
        [(_, _, kwargs)] = calls
        assert kwargs["json"] == {"name": "Nómina"}


BRIEF = "N8N-BRIEF-STOCK-20261128-2224"


@pytest.mark.unit
@pytest.mark.asyncio
class TestBriefTools:
    async def test_latest(self, calls):
        await server.get_latest_brief(CTX)
        assert [(m, p) for m, p, _ in calls] == [("GET", "/briefs/latest/")]

    async def test_get_and_delete_use_the_brief_path(self, calls):
        await server.get_brief(CTX, brief_id=BRIEF)
        await server.delete_brief(CTX, brief_id=BRIEF)
        assert [(m, p) for m, p, _ in calls] == [
            ("GET", f"/briefs/{BRIEF}/"),
            ("DELETE", f"/briefs/{BRIEF}/"),
        ]

    async def test_list_sends_only_the_filters_given(self, calls):
        await server.list_briefs(CTX, from_date="2026-11-01", limit=3)
        [(method, path, kwargs)] = calls
        assert (method, path) == ("GET", "/briefs/")
        assert kwargs["params"] == {"from_date": "2026-11-01", "limit": 3, "offset": 0}

    @pytest.mark.parametrize("bad_id", ["", "..", "a/b", "../account", "con espacios"])
    @pytest.mark.parametrize("tool", [server.get_brief, server.delete_brief])
    async def test_invalid_brief_id_does_not_call_the_api(self, calls, tool, bad_id):
        result = await tool(CTX, bad_id)
        assert "brief_id" in result and calls == []

    async def test_analysis_paths(self, calls):
        await server.get_latest_brief_analysis(CTX)
        await server.get_brief_analysis(CTX, brief_id=BRIEF)
        assert [(m, p) for m, p, _ in calls] == [
            ("GET", "/briefs/latest/analysis/"),
            ("GET", f"/briefs/{BRIEF}/analysis/"),
        ]

    async def test_analysis_rejects_invalid_ids(self, calls):
        result = await server.get_brief_analysis(CTX, "../account")
        assert "brief_id" in result and calls == []

    async def test_analysis_tells_the_agent_not_to_recommend(self):
        doc = server.get_latest_brief_analysis.__doc__ or ""
        assert "no des recomendaciones" in doc and "disclaimer" in doc

    async def test_generation_tools(self, calls):
        run = "11111111-2222-3333-4444-555555555555"
        await server.generate_brief(CTX)
        await server.get_brief_run(CTX, run_uuid=run)
        await server.list_brief_runs(CTX, limit=5)
        assert [(m, p) for m, p, _ in calls] == [
            ("POST", "/briefs/generate/"),
            ("GET", f"/briefs/runs/{run}/"),
            ("GET", "/briefs/runs/"),
        ]
        assert calls[2][2]["params"] == {"limit": 5, "offset": 0}

    async def test_run_uuid_is_validated(self, calls):
        result = await server.get_brief_run(CTX, "../briefs")
        assert "run_uuid" in result and calls == []

    async def test_generate_warns_about_cost(self):
        doc = server.generate_brief.__doc__ or ""
        assert "solo si el usuario lo pide" in doc

    async def test_delete_asks_the_agent_to_confirm(self):
        assert "confirmación explícita" in (server.delete_brief.__doc__ or "")
