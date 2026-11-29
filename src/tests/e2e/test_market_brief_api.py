"""Tests E2E de los briefs de mercado: los sube un bot (PUT) y los lee una IA (GET)."""

import copy

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine

from application.briefs.commands.upsert_market_brief import MAX_PAYLOAD_BYTES
from infrastructure.database.models.market_brief import MarketBriefModel

from ..idempotency import with_idempotency_key
from ..isolated_app import IsolatedApp, bearer, isolated_app

BRIEF_ID = "N8N-BRIEF-STOCK-20261128-2224"


def make_brief(
    brief_id: str = BRIEF_ID,
    brief_date: str = "2026-11-28",
    generated_at: str = "2026-11-28T22:24:00-06:00",
    **extra,
) -> dict:
    """Un brief con la forma del que genera n8n, recortado."""
    return {
        "id": brief_id,
        "title": brief_id,
        "schema_version": "1.1",
        "date": brief_date,
        "generated_at": generated_at,
        "timezone": "America/Mexico_City",
        "counts": {"critica": 0, "importante": 1, "informativa": 0, "total": 1},
        "portfolio_max_priority": "importante",
        "assets": [
            {
                "ticker": "VT",
                "bias": "incierto",
                "news": [
                    {
                        "id": f"{brief_id}-VT-01",
                        "level": "importante",
                        "title": "La Fed llega con un alza de tasas descontada",
                        "impact": {"direction": "baja", "magnitude": "medio"},
                        "confirmed": True,
                        "sources": [{"name": "BLS", "url": "https://www.bls.gov/"}],
                    }
                ],
            }
        ],
        "macro_factors": [{"factor": "USD/MXN", "affected_tickers": ["NAFTRAC"]}],
        **extra,
    }


async def create_key(http_client, auth_tokens, scopes: list[str]) -> dict[str, str]:
    response = await http_client.post(
        "/api-keys/",
        json={"name": "briefs-key", "scopes": scopes},
        headers=with_idempotency_key(auth_tokens.get_auth_headers()),
    )
    assert response.status_code == 201
    return {"X-API-Key": response.json()["raw_key"]}


async def upload(http_client, headers, brief: dict):
    return await http_client.put(f"/briefs/{brief['id']}/", json=brief, headers=headers)


@pytest.mark.e2e
@pytest.mark.asyncio
class TestUploadAndRead:
    async def test_upload_creates_the_brief(self, http_client, auth_tokens):
        response = await upload(
            http_client, auth_tokens.get_auth_headers(), make_brief()
        )

        assert response.status_code == 200
        body = response.json()
        assert body["created"] is True
        assert body["brief_id"] == BRIEF_ID
        assert body["brief_date"] == "2026-11-28"
        assert body["schema_version"] == "1.1"
        assert body["portfolio_max_priority"] == "importante"
        assert body["counts"]["total"] == 1
        assert "payload" not in body

    async def test_generated_at_is_stored_in_utc(self, http_client, auth_tokens):
        headers = auth_tokens.get_auth_headers()
        response = await upload(
            http_client,
            headers,
            make_brief(generated_at="2026-11-28T22:24:00-06:00"),
        )

        # 22:24 en México (UTC-6) son las 04:24 del día siguiente en UTC.
        assert response.json()["generated_at"].startswith("2026-11-29T04:24:00")
        # La hora original, con su zona, se conserva en el contenido.
        stored = await http_client.get(f"/briefs/{BRIEF_ID}/", headers=headers)
        assert stored.json()["payload"]["generated_at"] == "2026-11-28T22:24:00-06:00"

    async def test_payload_comes_back_exactly_as_uploaded(
        self, http_client, auth_tokens
    ):
        headers = auth_tokens.get_auth_headers()
        # Un campo que el servidor no conoce tampoco se pierde.
        brief = make_brief(campo_nuevo={"a": [1, 2, {"b": "ñandú"}]})
        await upload(http_client, headers, brief)

        response = await http_client.get(f"/briefs/{BRIEF_ID}/", headers=headers)

        assert response.status_code == 200
        assert response.json()["payload"] == brief

    async def test_uploading_the_same_id_replaces_it(self, http_client, auth_tokens):
        headers = auth_tokens.get_auth_headers()
        await upload(http_client, headers, make_brief())

        corrected = make_brief(portfolio_max_priority="critica")
        again = await upload(http_client, headers, corrected)

        assert again.status_code == 200
        assert again.json()["created"] is False
        assert again.json()["portfolio_max_priority"] == "critica"
        listed = await http_client.get("/briefs/", headers=headers)
        assert [b["brief_id"] for b in listed.json()] == [BRIEF_ID]
        stored = await http_client.get(f"/briefs/{BRIEF_ID}/", headers=headers)
        assert stored.json()["payload"] == corrected

    async def test_unknown_brief_is_404(self, http_client, auth_tokens):
        response = await http_client.get(
            "/briefs/NO-EXISTE/", headers=auth_tokens.get_auth_headers()
        )
        assert response.status_code == 404


@pytest.mark.e2e
@pytest.mark.asyncio
class TestListAndLatest:
    async def _seed(self, http_client, headers):
        # Se suben desordenados a propósito.
        for brief_id, day, time in [
            ("B-2", "2026-11-26", "2026-11-26T22:00:00-06:00"),
            ("B-4", "2026-11-28", "2026-11-28T22:24:00-06:00"),
            ("B-3", "2026-11-28", "2026-11-28T08:00:00-06:00"),
            ("B-1", "2026-11-25", "2026-11-25T22:00:00-06:00"),
        ]:
            response = await upload(
                http_client, headers, make_brief(brief_id, day, time)
            )
            assert response.status_code == 200

    async def test_list_is_newest_first_without_payload(self, http_client, auth_tokens):
        headers = auth_tokens.get_auth_headers()
        await self._seed(http_client, headers)

        response = await http_client.get("/briefs/", headers=headers)

        assert response.status_code == 200
        listed = response.json()
        assert [b["brief_id"] for b in listed] == ["B-4", "B-3", "B-2", "B-1"]
        assert all("payload" not in b for b in listed)

    async def test_list_filters_by_date_and_paginates(self, http_client, auth_tokens):
        headers = auth_tokens.get_auth_headers()
        await self._seed(http_client, headers)

        in_range = await http_client.get(
            "/briefs/",
            params={"from_date": "2026-11-26", "to_date": "2026-11-27"},
            headers=headers,
        )
        assert [b["brief_id"] for b in in_range.json()] == ["B-2"]

        page = await http_client.get(
            "/briefs/", params={"limit": 2, "offset": 1}, headers=headers
        )
        assert [b["brief_id"] for b in page.json()] == ["B-3", "B-2"]

    async def test_latest_is_the_most_recent_by_date_then_time(
        self, http_client, auth_tokens
    ):
        headers = auth_tokens.get_auth_headers()
        await self._seed(http_client, headers)

        response = await http_client.get("/briefs/latest/", headers=headers)

        assert response.status_code == 200
        assert response.json()["brief_id"] == "B-4"
        assert response.json()["payload"]["id"] == "B-4"

    async def test_latest_without_briefs_is_404(self, http_client, auth_tokens):
        response = await http_client.get(
            "/briefs/latest/", headers=auth_tokens.get_auth_headers()
        )
        assert response.status_code == 404


@pytest.mark.e2e
@pytest.mark.asyncio
class TestDelete:
    async def test_delete_removes_the_brief(self, http_client, auth_tokens):
        headers = auth_tokens.get_auth_headers()
        await upload(http_client, headers, make_brief())

        deleted = await http_client.delete(f"/briefs/{BRIEF_ID}/", headers=headers)
        assert deleted.status_code == 204

        gone = await http_client.get(f"/briefs/{BRIEF_ID}/", headers=headers)
        assert gone.status_code == 404
        assert (await http_client.get("/briefs/", headers=headers)).json() == []

    async def test_delete_unknown_is_404(self, http_client, auth_tokens):
        response = await http_client.delete(
            "/briefs/NO-EXISTE/", headers=auth_tokens.get_auth_headers()
        )
        assert response.status_code == 404

    async def test_can_upload_again_after_deleting(self, http_client, auth_tokens):
        headers = auth_tokens.get_auth_headers()
        await upload(http_client, headers, make_brief())
        await http_client.delete(f"/briefs/{BRIEF_ID}/", headers=headers)

        again = await upload(http_client, headers, make_brief())

        assert again.json()["created"] is True


@pytest.mark.e2e
@pytest.mark.asyncio
class TestValidation:
    @pytest.mark.parametrize(
        "missing", ["id", "date", "generated_at", "schema_version"]
    )
    async def test_required_fields(self, http_client, auth_tokens, missing):
        brief = make_brief()
        del brief[missing]

        response = await http_client.put(
            f"/briefs/{BRIEF_ID}/", json=brief, headers=auth_tokens.get_auth_headers()
        )

        assert response.status_code == 400
        # El error dice qué campo falta, para que quien sube el JSON sepa corregirlo.
        [detail] = response.json()["details"]
        assert detail["loc"] == ["body", missing]

    async def test_body_id_must_match_the_url(self, http_client, auth_tokens):
        response = await http_client.put(
            "/briefs/OTRO-ID/",
            json=make_brief(),
            headers=auth_tokens.get_auth_headers(),
        )
        assert response.status_code == 400
        assert response.json()["details"][0]["loc"] == ["body", "id"]

    @pytest.mark.parametrize(
        "field, value",
        [("date", "28/11/2026"), ("generated_at", "ayer por la noche")],
    )
    async def test_dates_must_be_iso(self, http_client, auth_tokens, field, value):
        response = await upload(
            http_client, auth_tokens.get_auth_headers(), make_brief(**{field: value})
        )
        assert response.status_code == 400
        assert response.json()["details"][0]["loc"] == ["body", field]

    async def test_latest_is_a_reserved_id(self, http_client, auth_tokens):
        response = await upload(
            http_client, auth_tokens.get_auth_headers(), make_brief("latest")
        )
        assert response.status_code == 400

    async def test_oversized_brief_is_rejected(self, http_client, auth_tokens):
        brief = make_brief(relleno="x" * MAX_PAYLOAD_BYTES)

        response = await upload(http_client, auth_tokens.get_auth_headers(), brief)

        assert response.status_code == 400

    async def test_body_must_be_a_json_object(self, http_client, auth_tokens):
        response = await http_client.put(
            f"/briefs/{BRIEF_ID}/",
            json=["no", "es", "un", "objeto"],
            headers=auth_tokens.get_auth_headers(),
        )
        assert response.status_code == 422

    @pytest.mark.parametrize(
        "bad_id, expected",
        [
            ("id con espacios", 422),
            ("x" * 101, 422),
            # Con "/" ya no es un solo segmento: no coincide con ninguna ruta.
            ("a%2Fb", 404),
        ],
    )
    async def test_invalid_id_in_url_never_reaches_the_handler(
        self, http_client, auth_tokens, bad_id, expected
    ):
        response = await http_client.get(
            f"/briefs/{bad_id}/", headers=auth_tokens.get_auth_headers()
        )
        assert response.status_code == expected

    async def test_failed_upload_stores_nothing(self, http_client, auth_tokens):
        headers = auth_tokens.get_auth_headers()
        brief = copy.deepcopy(make_brief())
        brief["date"] = "no-es-fecha"
        await upload(http_client, headers, brief)

        assert (await http_client.get("/briefs/", headers=headers)).json() == []


@pytest.mark.e2e
@pytest.mark.asyncio
class TestScopes:
    """n8n sube con `briefs:write`; la IA lee con `briefs:read` y no puede borrar."""

    async def test_write_key_uploads_and_deletes_but_cannot_read(
        self, http_client, auth_tokens
    ):
        writer = await create_key(http_client, auth_tokens, ["briefs:write"])

        uploaded = await upload(http_client, writer, make_brief())
        assert uploaded.status_code == 200
        for path in ("/briefs/", "/briefs/latest/", f"/briefs/{BRIEF_ID}/"):
            assert (await http_client.get(path, headers=writer)).status_code == 403
        deleted = await http_client.delete(f"/briefs/{BRIEF_ID}/", headers=writer)
        assert deleted.status_code == 204

    async def test_read_key_reads_but_cannot_write_or_delete(
        self, http_client, auth_tokens
    ):
        await upload(http_client, auth_tokens.get_auth_headers(), make_brief())
        reader = await create_key(http_client, auth_tokens, ["briefs:read"])

        for path in ("/briefs/", "/briefs/latest/", f"/briefs/{BRIEF_ID}/"):
            assert (await http_client.get(path, headers=reader)).status_code == 200
        assert (await upload(http_client, reader, make_brief())).status_code == 403
        deleted = await http_client.delete(f"/briefs/{BRIEF_ID}/", headers=reader)
        assert deleted.status_code == 403
        # Sigue ahí.
        still = await http_client.get(f"/briefs/{BRIEF_ID}/", headers=reader)
        assert still.status_code == 200

    async def test_key_with_other_scopes_is_forbidden(self, http_client, auth_tokens):
        other = await create_key(
            http_client, auth_tokens, ["transactions:read", "investments:write"]
        )

        assert (await http_client.get("/briefs/", headers=other)).status_code == 403
        assert (await upload(http_client, other, make_brief())).status_code == 403

    async def test_no_credentials_is_401(self, http_client):
        assert (await http_client.get("/briefs/")).status_code == 401
        response = await http_client.put(f"/briefs/{BRIEF_ID}/", json=make_brief())
        assert response.status_code == 401


@pytest_asyncio.fixture
async def api(tmp_path):
    """Una sesión de BD por petición y dos usuarios (ver `isolated_app`)."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'briefs.db'}")
    try:
        async with isolated_app(engine) as harness:
            yield harness
    finally:
        await engine.dispose()


@pytest.mark.e2e
@pytest.mark.asyncio
class TestRetriesAndOwnership:
    async def test_retry_with_the_same_idempotency_key_replays_the_response(
        self, api: IsolatedApp
    ):
        headers = with_idempotency_key(bearer(1))

        first = await upload(api.client, headers, make_brief())
        retry = await upload(api.client, headers, make_brief())

        assert first.json()["created"] is True
        assert retry.status_code == 200
        assert retry.json() == first.json()
        assert retry.headers["idempotent-replayed"] == "true"
        assert await api.count(MarketBriefModel) == 1

    async def test_a_user_cannot_see_or_delete_another_users_briefs(
        self, api: IsolatedApp
    ):
        await upload(api.client, bearer(1), make_brief())

        other = bearer(2)
        assert (await api.client.get("/briefs/", headers=other)).json() == []
        assert (
            await api.client.get("/briefs/latest/", headers=other)
        ).status_code == 404
        read = await api.client.get(f"/briefs/{BRIEF_ID}/", headers=other)
        assert read.status_code == 404
        deleted = await api.client.delete(f"/briefs/{BRIEF_ID}/", headers=other)
        assert deleted.status_code == 404
        assert await api.count(MarketBriefModel) == 1

    async def test_two_users_can_use_the_same_brief_id(self, api: IsolatedApp):
        mine = await upload(api.client, bearer(1), make_brief(titulo="mio"))
        theirs = await upload(api.client, bearer(2), make_brief(titulo="suyo"))

        assert mine.json()["created"] is True
        assert theirs.json()["created"] is True
        assert await api.count(MarketBriefModel) == 2
        stored = await api.client.get(f"/briefs/{BRIEF_ID}/", headers=bearer(1))
        assert stored.json()["payload"]["titulo"] == "mio"
