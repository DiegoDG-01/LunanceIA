"""Factory de modelos, armado del brief y redactor con pydantic-ai (sin red)."""

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from application.briefs.analysis.reader import parse_brief
from application.briefs.commands.upsert_market_brief import (
    UpsertMarketBriefCommand,
    _build_brief,
)
from application.briefs.generation.builder import build_brief
from application.briefs.generation.draft import (
    BriefDraft,
    DraftAsset,
    DraftEvent,
    DraftSource,
)
from application.interfaces.brief_writer import (
    BriefAssetRequest,
    BriefRequest,
    BriefWriterConfigError,
    BriefWriterError,
)
from domain.entities.securities.instrument import Instrument
from domain.objects.enums import InstrumentType, Market
from infrastructure.config.settings import settings
from infrastructure.external_services.agents import brief_writer as writer_module
from infrastructure.external_services.agents.brief_writer import (
    PydanticAIBriefWriter,
    UnconfiguredBriefWriter,
    _translate,
    build_brief_writer,
)
from infrastructure.external_services.agents.model_factory import (
    MOONSHOT_BASE_URL,
    OLLAMA_DEFAULT_BASE_URL,
    AIModelConfig,
    build_model,
)
from shared.exceptions.domain import InvalidAIProviderError

from .fakes import draft_for, news

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 3, 6, 30, tzinfo=ZoneInfo("America/Mexico_City"))


def request(*tickers: str) -> BriefRequest:
    return BriefRequest(
        brief_id="LUNANCE-BRIEF-20261203-0630",
        now=NOW,
        period_from=date(2026, 11, 30),
        period_to=date(2026, 12, 3),
        assets=tuple(BriefAssetRequest(t, f"Emisora {t}", "BMV") for t in tickers),
    )


def instruments(*tickers: str) -> dict[str, Instrument]:
    return {
        t: Instrument(
            id=i,
            uuid=f"uuid-{t}",
            market=Market.BMV,
            symbol=t,
            name=f"Emisora {t}",
            instrument_type=InstrumentType.STOCK,
            currency="MXN",
        )
        for i, t in enumerate(tickers, start=1)
    }


class TestModelFactory:
    @pytest.mark.parametrize(
        ("provider", "class_name"),
        [
            ("ollama", "OpenAIChatModel"),
            ("google-gla", "GoogleModel"),
            ("deepseek", "OpenAIChatModel"),
            ("anthropic", "AnthropicModel"),
            ("openai", "OpenAIResponsesModel"),
            ("moonshot", "OpenAIResponsesModel"),
        ],
    )
    def test_each_provider(self, provider, class_name):
        model = build_model(AIModelConfig(provider, "some-model", "key"))
        assert type(model).__name__ == class_name

    def test_ollama_without_base_url_goes_to_local_ollama_not_openai(self):
        model = build_model(AIModelConfig("ollama", "llama", ""))
        assert model is not None
        assert model.base_url is not None
        assert model.base_url.rstrip("/") == OLLAMA_DEFAULT_BASE_URL

    def test_moonshot_points_to_moonshot_without_a_base_url(self):
        model = build_model(AIModelConfig("moonshot", "kimi-k3.1-pro", "key"))
        assert model is not None and model.base_url is not None
        assert model.base_url.rstrip("/") == MOONSHOT_BASE_URL

    def test_test_provider_and_unknown(self):
        assert build_model(AIModelConfig("test", "x")) is None
        with pytest.raises(InvalidAIProviderError):
            build_model(AIModelConfig("nope", "x"))

    def test_unbuildable_model_gives_a_config_error_writer(self, monkeypatch):
        monkeypatch.setattr(settings, "AI_PROVIDER", "test")
        assert isinstance(build_brief_writer(), UnconfiguredBriefWriter)

    async def test_providers_without_server_search_are_rejected(self, monkeypatch):
        monkeypatch.setattr(settings, "AI_PROVIDER", "ollama")
        writer = build_brief_writer()
        assert isinstance(writer, UnconfiguredBriefWriter)
        with pytest.raises(BriefWriterConfigError, match="AI_PROVIDER"):
            await writer.write(request("AAA"))

    async def test_deepseek_declares_its_server_tools_and_plain_text(self):
        bodies: list[dict] = []

        def respond(messages, info: AgentInfo) -> ModelResponse:
            bodies.append(dict(info.model_settings or {}))
            assert info.function_tools == []
            assert list(info.model_request_parameters.native_tools) == []
            return ModelResponse(parts=[TextPart(_draft_json(info))])

        writer = PydanticAIBriefWriter(FunctionModel(respond), "m", provider="deepseek")
        await writer.write(request("AAA"))
        extra = bodies[0]["extra_body"]
        assert [t["type"] for t in extra["tools"]] == [
            "deepseek_web_search",
            "deepseek_read_url",
        ]
        assert extra["response_format"] == {"type": "text"}

    async def test_moonshot_declares_a_plain_web_search(self):
        bodies: list[dict] = []

        def respond(messages, info: AgentInfo) -> ModelResponse:
            bodies.append(dict(info.model_settings or {}))
            assert list(info.model_request_parameters.native_tools) == []
            return ModelResponse(parts=[TextPart(_draft_json(info))])

        writer = PydanticAIBriefWriter(FunctionModel(respond), "m", provider="moonshot")
        await writer.write(request("AAA"))
        # Sin `search_context_size`, que Kimi rechaza.
        assert bodies[0]["extra_body"] == {"tools": [{"type": "web_search"}]}

    def test_moonshot_does_not_ask_for_json_object(self):
        model = build_model(AIModelConfig("moonshot", "kimi-k3.1-pro", "key"))
        assert model is not None
        assert model.profile.get("supports_json_object_output") is False

    @pytest.mark.parametrize(
        "provider", ["google-gla", "anthropic", "openai", "moonshot", "deepseek"]
    )
    def test_uses_the_global_model(self, monkeypatch, provider):
        monkeypatch.setattr(settings, "AI_PROVIDER", provider)
        monkeypatch.setattr(settings, "AI_MODEL_ID", "some-model")
        monkeypatch.setattr(settings, "AI_API_KEY", "key")
        writer = build_brief_writer()
        assert isinstance(writer, PydanticAIBriefWriter)
        assert writer.model_name == f"{provider}:some-model"


class TestBuilder:
    def test_builds_a_schema_1_2_brief(self):
        req = request("AAA", "BBB")
        built = build_brief(req, draft_for(req), instruments("AAA", "BBB"))
        payload = built.payload

        assert payload["id"] == payload["title"] == req.brief_id
        assert payload["schema_version"] == "1.2"
        assert payload["date"] == "2026-12-03"
        assert payload["generated_at"] == "2026-12-03T06:30:00-06:00"
        assert payload["counts"] == {
            "critica": 1,
            "importante": 0,
            "informativa": 0,
            "total": 1,
        }
        assert payload["portfolio_max_priority"] == "critica"
        aaa, bbb = payload["assets"]
        assert aaa["symbol"] == "AAA" and aaa["instrument_uuid"] == "uuid-AAA"
        assert aaa["news"][0]["id"] == f"{req.brief_id}-AAA-01"
        assert bbb["no_relevant_news"] is True and bbb["max_priority"] == "ninguna"
        assert bbb["bias"] == "neutral"
        assert payload["sources"] == [
            {"title": "Reuters", "url": "https://www.reuters.com/x"}
        ]

    def test_passes_upload_validation_and_is_analyzable(self):
        req = request("AAA")
        payload = build_brief(req, draft_for(req), instruments("AAA")).payload
        _build_brief(
            UpsertMarketBriefCommand(user_id=1, brief_id=req.brief_id, payload=payload)
        )
        parsed = parse_brief(payload)
        assert parsed.assets[0].instrument_uuid == "uuid-AAA"
        assert parsed.warnings == []

    def test_fixes_what_the_model_got_wrong(self):
        req = request("AAA", "BBB")
        draft = BriefDraft(
            executive_summary=[],
            assets=[
                DraftAsset(
                    ticker=" aaa ",
                    bias="alza",
                    headline="h",
                    news=[
                        news("Sin fuente", sources=[]),
                        news(
                            "Fuente rota",
                            sources=[DraftSource(name="x", url="ftp://x")],
                        ),
                        news("Informativa", level="informativa"),
                        news("Crítica", level="critica"),
                    ],
                ),
                DraftAsset(ticker="NVDA", bias="alza", headline="inventado", news=[]),
            ],
            upcoming_events=[
                DraftEvent(date="2026-12-10", event="Fed", level="importante"),
                DraftEvent(date="pronto", event="Algo", level="informativa"),
            ],
        )
        built = build_brief(req, draft, instruments("AAA", "BBB"))
        aaa, bbb = built.payload["assets"]

        assert [n["title"] for n in aaa["news"]][0] == "Crítica"
        unconfirmed = {n["title"]: n["confirmed"] for n in aaa["news"]}
        assert unconfirmed["Sin fuente"] is False
        assert unconfirmed["Fuente rota"] is False
        assert bbb["no_relevant_news"] is True
        assert [a["ticker"] for a in built.payload["assets"]] == ["AAA", "BBB"]
        assert [e["event"] for e in built.payload["upcoming_events"]] == ["Fed"]
        assert any("NVDA" in note for note in built.notes)
        assert any("BBB" in note for note in built.notes)


def _draft_json(info: AgentInfo) -> str:
    return json.dumps(draft_for(request("AAA")).model_dump())


class TestWriter:
    async def test_returns_the_draft_and_usage(self):
        def respond(messages, info: AgentInfo) -> ModelResponse:
            return ModelResponse(parts=[TextPart(_draft_json(info))])

        writer = PydanticAIBriefWriter(FunctionModel(respond), "fake:model")
        result = await writer.write(request("AAA"))

        assert result.draft.assets[0].ticker == "AAA"
        assert result.usage.requests == 1
        assert result.model_name == "fake:model"

    async def test_prompt_has_only_symbol_name_and_market(self):
        seen: list[str] = []

        def respond(messages, info: AgentInfo) -> ModelResponse:
            seen.append(str(messages[0]))
            return ModelResponse(parts=[TextPart(_draft_json(info))])

        await PydanticAIBriefWriter(FunctionModel(respond), "m").write(request("AAA"))
        assert "AAA | Emisora AAA | BMV" in seen[0]

    async def test_invalid_output_fails_after_retries(self):
        calls = []

        def respond(messages, info: AgentInfo) -> ModelResponse:
            calls.append(1)
            return ModelResponse(parts=[TextPart("no es json")])

        with pytest.raises(BriefWriterError) as raised:
            await PydanticAIBriefWriter(FunctionModel(respond), "m").write(
                request("AAA")
            )
        assert not raised.value.retryable
        assert len(calls) == writer_module.OUTPUT_RETRIES + 1
        # Los tokens de una corrida fallida también se cuentan.
        assert raised.value.usage.requests == len(calls)

    async def test_uses_the_model_search_never_a_local_one(self):
        seen: list[AgentInfo] = []

        def respond(messages, info: AgentInfo) -> ModelResponse:
            seen.append(info)
            return ModelResponse(parts=[TextPart(_draft_json(info))])

        await PydanticAIBriefWriter(FunctionModel(respond), "m").write(request("AAA"))
        [info] = seen
        assert info.function_tools == []
        kinds = {t.kind for t in info.model_request_parameters.native_tools}
        assert kinds == {"web_search", "web_fetch"}

    async def test_model_without_native_search_fails_as_config_error(self):
        class NoNativeSearch(FunctionModel):
            @classmethod
            def supported_native_tools(cls):
                return frozenset()

        def respond(messages, info: AgentInfo) -> ModelResponse:
            raise AssertionError("no debería llegar al modelo")

        writer = PydanticAIBriefWriter(NoNativeSearch(respond), "m")
        with pytest.raises(BriefWriterConfigError):
            await writer.write(request("AAA"))

    @pytest.mark.parametrize(
        ("status", "config", "retryable"),
        [
            (401, True, False),
            (404, True, False),
            (429, False, True),
            (503, False, True),
            (400, False, False),
        ],
    )
    def test_http_errors(self, status, config, retryable):
        error = _translate(ModelHTTPError(status_code=status, model_name="m"))
        assert isinstance(error, BriefWriterConfigError) is config
        assert error.retryable is retryable

    async def test_unconfigured_writer(self):
        with pytest.raises(BriefWriterConfigError):
            await UnconfiguredBriefWriter("sin modelo").write(request("AAA"))
