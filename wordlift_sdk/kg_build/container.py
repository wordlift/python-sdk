from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from wordlift_sdk.container.application_container import ApplicationContainer
from wordlift_sdk.protocol import Context
from wordlift_sdk.protocol.web_page_import_protocol import (
    WebPageImportProtocolInterface,
)
from wordlift_sdk.workflow.kg_import_workflow import KgImportWorkflow
from wordlift_sdk.workflow.url_handler.default_url_handler import DefaultUrlHandler
from wordlift_sdk.workflow.url_handler.ingestion_web_page_scrape_url_handler import (
    IngestionWebPageScrapeUrlHandler,
)
from wordlift_sdk.workflow.url_handler.url_handler import UrlHandler

from .import_metadata import IMPORT_HASH_LOOKUP_EXTENSION, GraphQlImportHashLookup

logger = logging.getLogger(__name__)


class KgBuildApplicationContainer(ApplicationContainer):
    """Generic application container for KG cloud imports."""

    def __init__(self, configuration_provider):
        super().__init__(configuration_provider)
        self.protocol: Optional[WebPageImportProtocolInterface] = None
        self._fetch_executor: Optional[ThreadPoolExecutor] = None

    def _concurrency(self) -> int:
        return int(self._configuration_provider.get_value("CONCURRENCY", 2))

    def _get_fetch_executor(self) -> ThreadPoolExecutor:
        # One thread per concurrent URL: a fetch blocks its thread for the whole
        # crawler round trip, so a smaller pool (the loop's default executor is
        # min(32, cpu_count + 4)) would cap fetches below CONCURRENCY.
        if self._fetch_executor is None:
            self._fetch_executor = ThreadPoolExecutor(
                max_workers=self._concurrency(), thread_name_prefix="worai_fetch"
            )
        return self._fetch_executor

    def close(self) -> None:
        """Release the fetch threads; the next handler gets a new pool."""
        if self._fetch_executor is not None:
            self._fetch_executor.shutdown(wait=False)
            self._fetch_executor = None

    def set_protocol(self, protocol: WebPageImportProtocolInterface):
        self.protocol = protocol

    async def get_context(self) -> Context:
        context = await super().get_context()
        if IMPORT_HASH_LOOKUP_EXTENSION not in context.extensions:
            context.extensions[IMPORT_HASH_LOOKUP_EXTENSION] = GraphQlImportHashLookup(
                await self.create_gql_client_provider()
            )
        return context

    async def create_web_page_scrape_url_handler(
        self,
    ) -> IngestionWebPageScrapeUrlHandler:
        ingest_loader = self._configuration_provider.get_value(
            "INGEST_LOADER", "web_scrape_api"
        )
        ingest_timeout_ms = self._configuration_provider.get_value(
            "INGEST_TIMEOUT_MS", 30000
        )
        logger.info(
            "Using ingestion bridge config: loader=%s timeout_ms=%s",
            ingest_loader,
            ingest_timeout_ms,
        )
        if self.protocol is None:
            raise RuntimeError(
                "KG build protocol is required before creating handlers."
            )

        return IngestionWebPageScrapeUrlHandler(
            context=await self.get_context(),
            configuration_provider=self._configuration_provider,
            web_page_scrape_callback=self.protocol,
            fetch_executor=self._get_fetch_executor(),
        )

    async def create_kg_import_workflow(self) -> KgImportWorkflow:
        concurrency = self._concurrency()
        logger.info("URL fetch concurrency: %d", concurrency)
        url_source = await self.create_new_or_changed_source()

        return KgImportWorkflow(
            context=await self.get_context(),
            url_source=url_source,
            url_handler=await self.create_multi_url_handler(),
            concurrency=concurrency,
        )

    async def create_multi_url_handler(self) -> UrlHandler:
        handlers: list[UrlHandler] = [
            await self.create_web_page_scrape_url_handler(),
        ]
        if (
            self._configuration_provider.get_value("GOOGLE_SEARCH_CONSOLE", True)
            is True
        ):
            handlers.append(await self.create_search_console_url_handler())

        return DefaultUrlHandler(url_handler_list=handlers)
