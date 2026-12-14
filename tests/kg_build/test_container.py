from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from wordlift_sdk.configuration import ConfigurationProvider
from wordlift_sdk.container.application_container import ApplicationContainer
from wordlift_sdk.kg_build.container import KgBuildApplicationContainer
from wordlift_sdk.kg_build.import_metadata import (
    IMPORT_HASH_LOOKUP_EXTENSION,
    GraphQlImportHashLookup,
)
from wordlift_sdk.workflow.url_handler.default_url_handler import DefaultUrlHandler
from wordlift_sdk.workflow.url_handler.ingestion_web_page_scrape_url_handler import (
    IngestionWebPageScrapeUrlHandler,
)
from wordlift_sdk.workflow.url_handler.search_console_url_handler import (
    SearchConsoleUrlHandler,
)


def _make_provider(overrides: dict[str, object] | None = None) -> ConfigurationProvider:
    config = {
        "API_URL": "https://api.wordlift.io",
        "WORDLIFT_KEY": "test-key",
    }
    if overrides:
        config.update(overrides)

    provider = MagicMock(spec=ConfigurationProvider)
    provider.get_value.side_effect = lambda key, default=None: config.get(key, default)
    return provider


@pytest.mark.asyncio
async def test_create_multi_url_handler_includes_search_console_by_default():
    container = KgBuildApplicationContainer(configuration_provider=_make_provider())
    web_handler = MagicMock()
    gsc_handler = MagicMock(spec=SearchConsoleUrlHandler)
    container.create_web_page_scrape_url_handler = AsyncMock(return_value=web_handler)
    container.create_search_console_url_handler = AsyncMock(return_value=gsc_handler)

    handler = await container.create_multi_url_handler()

    assert isinstance(handler, DefaultUrlHandler)
    assert handler._url_handler_list == [web_handler, gsc_handler]


@pytest.mark.asyncio
async def test_create_multi_url_handler_disables_search_console_when_configured():
    container = KgBuildApplicationContainer(
        configuration_provider=_make_provider({"GOOGLE_SEARCH_CONSOLE": False})
    )
    web_handler = MagicMock()
    container.create_web_page_scrape_url_handler = AsyncMock(return_value=web_handler)
    container.create_search_console_url_handler = AsyncMock()

    handler = await container.create_multi_url_handler()

    assert isinstance(handler, DefaultUrlHandler)
    assert handler._url_handler_list == [web_handler]
    container.create_search_console_url_handler.assert_not_called()


@pytest.mark.asyncio
async def test_create_web_page_scrape_url_handler_passes_protocol_callback():
    protocol = MagicMock()
    container = KgBuildApplicationContainer(configuration_provider=_make_provider())
    container.set_protocol(protocol)
    container.get_context = AsyncMock(return_value=MagicMock())

    handler = await container.create_web_page_scrape_url_handler()

    assert isinstance(handler, IngestionWebPageScrapeUrlHandler)
    assert handler._web_page_scrape_callback is protocol


@pytest.mark.asyncio
async def test_create_web_page_scrape_url_handler_requires_protocol():
    container = KgBuildApplicationContainer(configuration_provider=_make_provider())
    container.get_context = AsyncMock(return_value=MagicMock())
    with pytest.raises(RuntimeError, match="KG build protocol is required"):
        await container.create_web_page_scrape_url_handler()


@pytest.mark.asyncio
async def test_create_kg_import_workflow_uses_concurrency_override():
    container = KgBuildApplicationContainer(
        configuration_provider=_make_provider({"CONCURRENCY": 7})
    )
    container.get_context = AsyncMock(return_value=MagicMock())
    container.create_new_or_changed_source = AsyncMock(return_value=MagicMock())
    container.create_multi_url_handler = AsyncMock(return_value=MagicMock())
    workflow = await container.create_kg_import_workflow()
    assert workflow._concurrency == 7


@pytest.mark.asyncio
async def test_get_context_registers_graphql_import_hash_lookup(monkeypatch):
    context = SimpleNamespace(extensions={})
    monkeypatch.setattr(
        ApplicationContainer, "get_context", AsyncMock(return_value=context)
    )
    container = KgBuildApplicationContainer(configuration_provider=_make_provider())

    assert await container.get_context() is context
    assert isinstance(
        context.extensions[IMPORT_HASH_LOOKUP_EXTENSION], GraphQlImportHashLookup
    )


@pytest.mark.asyncio
async def test_get_context_keeps_a_lookup_already_registered(monkeypatch):
    lookup = object()
    context = SimpleNamespace(extensions={IMPORT_HASH_LOOKUP_EXTENSION: lookup})
    monkeypatch.setattr(
        ApplicationContainer, "get_context", AsyncMock(return_value=context)
    )
    container = KgBuildApplicationContainer(configuration_provider=_make_provider())

    await container.get_context()

    assert context.extensions[IMPORT_HASH_LOOKUP_EXTENSION] is lookup


@pytest.mark.asyncio
async def test_fetch_executor_has_one_thread_per_concurrent_url():
    container = KgBuildApplicationContainer(
        configuration_provider=_make_provider({"CONCURRENCY": 30})
    )
    container.set_protocol(MagicMock())
    container.get_context = AsyncMock(return_value=MagicMock())

    first = await container.create_web_page_scrape_url_handler()
    second = await container.create_web_page_scrape_url_handler()

    executor = first._fetch_executor
    assert executor is second._fetch_executor
    assert executor._max_workers == 30
    container.close()
    assert container._fetch_executor is None


def test_close_without_executor_is_a_no_op():
    container = KgBuildApplicationContainer(configuration_provider=_make_provider())
    container.close()
    assert container._fetch_executor is None
