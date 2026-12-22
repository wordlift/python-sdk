# Changelog

## Unreleased

### Fixed

- Postprocessor worker logs reach the sync log. Workers configure logging at the
  parent's level (`WORDLIFT_POSTPROCESSOR_LOG_LEVEL`) and the parent drains their
  stderr on a thread, re-logging each line under its original logger and level.
  Before, `persistent` workers' stderr was read only when a worker died, so every
  log line was lost, and a worker that had written about 64 KB to stderr blocked
  on its next write until the job raised `subprocess.TimeoutExpired` (#76).
- `persistent` workers get up to 5 s to exit after `shutdown` before they are
  killed, so their last log lines are not lost.

## 8.10.0 - 2026-12-14

### Changed

- FAQPage rules move from `google-faqpage.ttl` to the new WordLift rule set
  (`wordlift-faqpage.ttl`), on by default. Google no longer supports FAQ rich
  results, but WordLift still validates FAQPage markup. Issues now report
  `rule_set="wordlift-faqpage"`.

## 8.9.0 - 2026-12-07

### Added

- `load_profile_config(path, profile="<name>")` resolves only the selected
  profile and the profiles it inherits from. An unset `${ENV_VAR}` that only
  other profiles use no longer fails the load, so a CI job can export just the
  selected profile's key. A missing variable in the selected profile still
  fails with the profile and variable name. Without `profile`, every profile is
  resolved, as before.

## 8.8.5 - 2026-12-01

### Fixed

- The Google carousel rule (`google-carousels-beta.ttl`) no longer fails an
  `ItemList` that mixes `LocalBusiness`, `Product` or `Event` items with
  untyped items, such as a plain URL string or an `@id` reference. Google's
  Rich Results Test accepts these lists. RDFS inference gives every node a
  type, so the rule never saw an item as untyped; it now checks for a
  schema.org type. An item with any other schema.org type, for example a
  `Person`, is still an error, and the rule now also checks lists that hold
  `LocalBusiness`, `Product` or `Event` nodes directly in `itemListElement`.

## 8.8.4 - 2026-11-22

### Changed

- The `simple` loader's `INGEST_LOAD_NETWORK_ERROR` now says why the request
  failed (`HTTP 403 Forbidden`, `timed out`, ...) and adds `status_code`,
  `cf_mitigated` (Cloudflare challenge header), `root_exception_type`,
  `root_exception_message` and `timeout_ms` to the failure diagnostics, which
  the ingestion URL handler includes in its error log. Read timeouts and
  connection resets carry the same diagnostics.

## 8.8.3 - 2026-11-21

### Fixed

- Canonical IDs no longer re-mint a page's existing KG IRI when the page root
  is linked from another node (for example `FAQPage.about`) and the page also
  has a node nothing links to (#62). The lookup IRI used to go only to
  unlinked subjects, so the root got a new IRI and the sync wrote a duplicate
  entity. Unlinked subjects that match the lookup still keep the IRI exactly
  as before; when none matches, the best-ranked match takes it (already on
  the IRI, then page root type, then entity root type, then the smallest
  IRI). Dependents and nested actions never take it, and the fallback is
  skipped when another subject already holds the IRI, so entities are never
  merged. Several subjects carrying the same page URL now log a
  `canonical_ids: N subjects match lookup IRI` warning: the page URL belongs
  on the main entity only. Applies to both `legacy` and `dependency_graph`.

## 8.8.2 - 2026-11-20

### Fixed

- Redirected pages no longer overwrite the entity of the URL that was
  requested. When the fetched page's final URL is a different page (compared
  with a sorted query string and no fragment), the ingestion and web page
  scrape URL handlers skip the import and log a warning
  `redirect <requested> -> <final>`. Scheme and host case, default ports, path
  percent-encoding, query order and fragments do not count as a redirect.
  Set `FOLLOW_REDIRECTS = "import_final"` (or `follow_redirects=` on
  `WebPageScrapeUrlHandler`) to import the final URL as its own page instead,
  without the requested URL's IRI or import hash. The default is `skip`. An
  IRI is never reused across URLs. `WebPageImportUrlHandler` is not covered.
- `NewOrChangedUrlSource` yields each URL once per run, even when the URL
  provider lists it more than once or several entities in the graph share its
  `schema:url`. It keeps the entity with the
  latest `date_imported` (ties: smallest IRI) and logs a warning with the
  number of URLs that had more than one IRI.

## 8.8.1 - 2026-11-18

### Changed

- Three Google structured data rules that Google's Rich Results Test treats
  as optional are now warnings instead of errors: a `SoftwareApplication`
  (including `WebApplication` and `MobileApplication`) without a price in its
  offer, a `SoftwareApplication` with neither `aggregateRating` nor `review`,
  and a `BreadcrumbList` with a single `ListItem`. They are still reported, so
  pages with these gaps show warnings but no longer fail.

## 8.8.0 - 2026-11-11

### Changed

- The Google structured data SHACL rule sets (`google-*.ttl`) are replaced
  with rules derived from Google's structured data documentation. Each rule is
  tied to a quoted line of the docs: properties in the docs' Required tables
  are errors, Recommended ones are warnings. Rules apply to subtypes of the
  documented types (for example `WebApplication` and `MobileApplication` for
  software apps, and LocalBusiness subtypes such as `Restaurant`), and
  context types such as `Offer` or `QuantitativeValue` are checked only where
  the docs place them, instead of everywhere. Expect far fewer errors and
  warnings, and some new errors on subtypes the previous rules did not check.
  `google-faqpage.ttl` is unchanged.
- `wordlift_sdk.ingestion.type_classification` uses a fixed list of Google
  types instead of reading `sh:targetClass` from the rule files. The list is
  the same 69 types as before.

## 8.7.0 - 2026-11-04

### Added

- The crawler loader sends `CRAWLER_TARGET_LOAD_EVENT` (`crawler_target_load_event`
  in worai profiles) to `/crawler/fetch` as `target_load_event`. `networkidle`
  makes the crawler wait for the network to go idle before it captures a
  JavaScript-rendered page, so content rendered after hydration (prices, stock
  state) is in the HTML; until now a JavaScript render was always captured at
  DOMContentLoaded. The crawler accepts it only with `js_render_mode=enabled`
  and `proxy_mode=disabled`. Unset, the request is unchanged.

## 8.6.2 - 2026-10-29

### Changed

- Requires `wordlift-client` 1.222.0 or later. Versions 1.219.0 to 1.221.0
  require the deprecated `html` key in crawler `/fetch` responses, so the
  crawler loader would fail on every page once the crawler stops sending it.

## 8.6.1 - 2026-10-28

### Changed

- The crawler loader reads the fetched document from `FetchResponse.body`
  instead of `html`, which crawler 0.16.0 deprecates. The values are the same,
  so loaded pages do not change. Requires `wordlift-client` 1.219.0 or later.

## 8.6.0 - 2026-10-27

### Added

- Graph writes (`patch_all` and the `put` strategy) stamp `seovoc:dateImported`
  (UTC `xsd:dateTime`) on the first-level subjects they write. It is set only
  when the write goes ahead: a graph skipped because its import hash is
  unchanged keeps its stored date, so the date tells when the content last
  changed. The date is not part of the import hash, so stored hashes still
  match and nothing is rewritten on upgrade.

### Fixed

- Static templates are no longer rewritten on every run. With
  `import_hash_mode = "on"`, the SDK reads the `seovoc:importHash` stored on
  their first-level subjects (GraphQL `resource(iri:)`, private properties)
  and skips the write when every subject stores the hash the templates produce
  now. A missing or mixed hash, or a failed lookup, writes them as before.
  `KgBuildApplicationContainer` registers the lookup in
  `Context.extensions["kg_build.import_hash_lookup"]`; supply your own
  `ImportHashLookup` there to replace it.
- `NewOrChangedUrlSource` (`overwrite = false`) keeps URLs that have no sitemap
  `lastmod`. Once `seovoc:dateImported` exists it used to drop them for good;
  now the import hash decides whether they are written. A URL whose `lastmod`
  moves without a content change is still fetched on each run until it changes.
  Projects with `overwrite = false` whose entities already carry
  `seovoc:dateImported` from another writer will fetch more URLs per run.

### Changed

- Import-hash handling moved to `wordlift_sdk.kg_build.import_metadata`
  (vocabulary, subject selection, hashing and `ImportWritePlanner`). The `put`
  and `patch` strategies now share one write decision; stored hashes are
  unchanged. `entity_patcher.SEOVOC_IMPORT_HASH` is still importable.
- With the `put` strategy, nested dataset subjects no longer keep the previous
  run's `seovoc:importHash`; only first-level subjects carry it, as with `patch`.
- With the `put` strategy, a graph whose only unreferenced subject was outside
  the dataset (no `<dataset>/<type>/<id>` IDs) is now written; it used to be
  dropped silently.

## 8.5.1 - 2026-10-23

### Fixed

- `GraphQueue.put` now retries a failed `PUT /entities`. It used to record the
  graph as written before sending it, so any retried failure (5xx, 400,
  timeout, dropped connection) was logged once, the retry skipped the write
  and returned success, the URL was not counted as failed, and graph sync
  exited 0. A write that still fails after all retries now raises, so the URL
  is reported as failed. Runs that were silently losing writes will now fail.
  Custom `web_page_import_protocol.py` overrides that push to `graph_queue`
  will see these exceptions too.
- `EntityPatchQueue.put` stops after 5 attempts. It used to retry a failing
  patch forever, which hung `patch`-strategy runs until the job timed out.
- A static-template write that fails is no longer retried by every later URL
  callback in turn. Later callbacks fail at once with a one-line
  `Static templates were not written: …` message (error type and HTTP status,
  without headers or body), so the run ends quickly when the API is down.
- A `data/templates/*.ttl.liquid` template whose Turtle cannot be parsed or
  whose graph cannot be written now fails the run. It used to be logged and
  ignored. (Liquid rendering errors already failed the run.) Logs name the
  template file instead of printing its source.
- `WebPageImportUrlHandler` and `WebPageScrapeUrlHandler` retry only the
  import or scrape request, then call the callback once. They used to retry
  the callback too, so a failing graph write was multiplied by both retry
  layers (up to 25 writes per URL) and the page was re-imported or re-scraped
  on every attempt. When retries run out they now raise the real error instead
  of `tenacity.RetryError`, so failed-URL messages name the cause.
- A failing write is logged once instead of once per attempt with a full
  traceback and HTTP body. Each retry logs one warning line
  (`<call> failed (<error summary>); attempt n of 5, retrying in <s>s`), and
  the final error is reported once as a failed URL.
- KG build `patch` writes: when one entity patch fails, `patch_all` now
  cancels and awaits its sibling patches before raising, instead of leaving
  them running unawaited.
- The adaptive patch concurrency limit no longer drifts upward when it steps
  down or up while patches are in flight. It is now an `anyio.CapacityLimiter`
  resized in place, so permits already held are returned to the same limiter.
- A patch concurrency limit stepped down to 1 now steps back up on sustained
  success. It used to switch `patch_all` to a sequential path that never
  stepped up again.
- A transient error on an entity patch, once `EntityPatchQueue` has used its 5
  attempts, steps the patch concurrency down and fails the URL. `patch_all`
  used to retry a 429 or 5xx once more on top of the queue's retries.

### Changed

- One retry decorator, `retry_transient` in `wordlift_sdk.protocol.retry_policy`,
  now covers the entity write queues and the import and scrape requests of
  `WebPageImportUrlHandler` and `WebPageScrapeUrlHandler`. It makes 5 attempts
  with exponential backoff and jitter (about 30s of waiting in total).
- Only transient errors are retried, as decided by
  `wordlift_sdk.protocol.errors.is_transient_error`: transport errors, `429`
  (newly retried) and `5xx`. A `400 Bad Request` or a response validation error
  is no longer retried, on writes or on import and scrape requests, so it
  fails the URL on the first attempt.
- `wordlift_sdk.protocol.errors.summarize_error` gives a one-line error
  description without HTTP headers or body.
- `GraphQueue` hashes a graph once per `put`, not once per retry attempt.
- The `kg-build` extra declares `anyio` directly (it was already installed
  through `gql`).

## 8.5.0 - 2026-10-02

### Changed

- KG build canonical IDs are ASCII, transliterated with `anyascii` using
  `account.language`; non-ASCII names without a URL get a stable hash suffix.
  Generated IDs can change for those entities.

### Fixed

- Sitemap `lastmod` values in mixed formats or time zones are parsed instead
  of being dropped.

## 8.4.7 - 2026-09-18

### Fixed

- Breadcrumb SHACL validation now requires `item` on every `ListItem` except
  the one with the highest `position`, matching Google's rule that only the
  last entry may omit it. A trail missing `item` on a first or middle entry
  used to validate clean. A `position` that cannot be ranked numerically is
  reported too.

## 8.4.6 - 2026-09-11

### Fixed

- Google Analytics measurement traffic is now blocked inside Chromium's network
  stack with `Network.setBlockedURLs` instead of Playwright route interception,
  which stopped answering once a page closed and let undecided requests through.
  The policy applies to every page a context opens, and covers credentialed and
  non-default-port URLs.

## 8.4.5 - 2026-09-09

### Fixed

- Breadcrumb SHACL validation no longer requires `item` on every `ListItem`,
  matching Google's documented rule that the final entry in a
  `BreadcrumbList` may omit it. The shape now permits at most one entry
  without `item` and still reports a violation when two or more are missing.

## 8.4.4 - 2026-09-08

### Fixed

- Broadened the GA4 block policy in render.py. Beyond the known analytics
  hosts, we now also block observed alternate hosts with known collection 
  paths `/{g,j,r,mp,batch}/collect`.

## 8.4.3 - 2026-08-19

### Fixed

- Schema.org range validation no longer warns when a property expecting a
  `Thing` (e.g. breadcrumb `ListItem.item`, `Review.itemReviewed`) references
  a node without an explicit `@type`, since `Thing` is schema.org's universal
  base class and any referenced resource already satisfies it.

## 8.4.2 - 2026-08-19

### Fixed

- Breadcrumb SHACL validation no longer flags `ListItem.name` as missing when
  `item` is a `Thing` that itself carries a `name`, matching Google's
  documented requirement that `name` is only mandatory when `item` is a bare
  URL.

## 8.4.1 - 2026-08-06

### Changed

- Playwright rendering now blocks requests to direct Google Analytics
  measurement hosts while leaving Google Tag Manager and advertising endpoints
  available.
- Service workers are blocked for rendered browser contexts so background
  activity cannot bypass the analytics request guard.

## 8.4.0 - 2026-07-31

### Added

- SHACL validation issues now carry a `node_pointer` (JSON Pointer to the
  offending JSON-LD node) alongside `value` and `constraint_component`, so
  hosts can point at the exact node that failed instead of a graph identifier.
- `assign_stable_jsonld_ids` and `format_shacl_path` are exported from
  `wordlift_sdk.validation` for callers rendering their own issue output.

### Changed

- JSON-LD input is given deterministic `@id`s before validation, so report
  focus nodes stay stable across runs instead of varying with randomly
  generated blank-node labels.
- `ValidationIssue.result_path` is now a readable property name (`price`,
  `address.addressCountry`) rather than a raw IRI, and `focus_node` is `None`
  for nodes without an `@id` instead of an internal blank-node label.

## 8.3.8 - 2026-07-15

### Changed

- Removed the `Referer: https://wordlift.io` header from browser-like fetch
  requests (`simple` / `playwright` loaders and sitemap discovery), so client
  sites no longer see `wordlift.io` referral traffic in their analytics.

## 8.3.7 - 2026-07-13

### Fixed

- Schema.org grammar validation now warns when a known property is used on an
  incompatible type, while respecting subclass closure and multi-type union
  semantics.
- Graph audits now surface the same Schema.org property-domain warnings as
  direct structured-data validation.

### Changed

- Schema.org grammar and subclass ontology artifacts are generated from the
  same official source graph so property-domain validation is preserved across
  grammar refreshes.

## 8.3.6 - 2026-07-03

### Changed

- Relaxed the optional `pyoxigraph` dependency bound so graph KPI streaming mode
  can resolve on Python versions where newer compatible wheels are required.

## 8.3.5 - 2026-07-03

### Changed

- Graph KPI streaming mode now uses a tolerant N-Triples parser when available,
  avoiding empty KPI snapshots for exports containing Unicode IRI characters.
- The graph optional dependency set now includes `pyoxigraph` for
  memory-bounded KPI parsing.

## 8.3.4 - 2026-07-03

### Changed

- Graph KPI API payloads now emit canonical KPI field names, include a
  normalized `graph_health_score`, and retain diagnostic counters without
  legacy aliases.

## 8.3.3 - 2026-06-29

### Added

- Graph audit KPI snapshot helpers for compact graph-health payloads suitable
  for WordLift API uploads.

### Changed

- Graph audit schema-compliance subgraph assembly now indexes subject IRIs by
  prefix, avoiding repeated full-subject scans on large exports.

## 8.3.1 - 2026-06-23

### Added

- Bump `wordlift-client` dependency to `>=1.182.0` to pick up fixes related
  to API spec Security conflicts.

## 8.3.0 - 2026-05-29

### Added

- `KgImportResult` dataclass returned by `KgImportWorkflow.run()`: typed
  result carrying `url_count`, `failures` (`list[FailedUrl]`), `ok`, and
  `elapsed_seconds` (full run duration).
- `FailedUrl` dataclass in `DefaultUrlHandler`: captures `timestamp`, `url`,
  `handler_name`, and `message` for every URL handler exception.
- `report_util` module: `render_as_markdown`, `render_as_csv`, `write_report`
  pure functions for rendering and persisting sync reports.
- `output_dir` field on `CloudWorkflowConfig`: when set, writes
  `graph_sync_report.md` (always) and `graph_sync_failures.csv` (on failure)
  after each run.
- Markdown report includes a summary table (total URLs, successes, failures,
  success rate, execution time) and a top-10 error groups table with clickable
  example URLs and full error text.

### Changed

- `run_cloud_workflow` and `main.run_kg_import_workflow` now raise
  `SystemExit("Total URLs: X, Successes: Y, Failures: Z")` when any URL handler
  failure is detected, instead of exiting silently.
- `rml_mapping.apply_mapping` now re-raises processing exceptions (YARRRML
  parse errors, missing dataset URI) instead of swallowing them into
  `MappingResult(graph=None)`, so mapping failures surface in
  `KgImportResult.failures` alongside HTTP errors.

## 8.2.1 - 2026-05-19

### Changed

- Remove hardcoded version pins from `README.md`, `docs/INDEX.md`, and
  `specs/INDEX.md`; they now point to `CHANGELOG.md` instead.

## 8.2.0 - 2026-05-19

### Added

- `CrawlerLoaderAdapter` now populates `fetch_meta["resources"]` with a flat
  list of `{url, status, resource_type}` dicts when the crawler response
  includes a HAR payload; the key is omitted when HAR is absent.

## 8.1.0 - 2026-05-18

### Added

- New `crawler` ingestion loader backed by `FetchApi`, supporting configurable
  JS rendering (`CRAWLER_JS_RENDER_MODE`), proxy mode (`CRAWLER_PROXY_MODE`),
  and custom user-agent (`CRAWLER_USER_AGENT`) via env vars.
- Retry support with retryable error classification (5xx / 429) for the
  crawler loader.

### Changed

- Bump `wordlift-client` dependency to `>=1.166.0` to pick up `FetchApi`,
  `FetchJsRenderMode`, and `ProxyMode`.
- Bump package version to `8.1.0`.

## 8.0.17 - 2026-05-07

### Fixed

- `kg_build` postprocessor contexts now inject
  `Context.extensions["kg_build.iri_lookup"]` from the callback URL and
  `existing_web_page_id`, allowing the trailing canonical ID postprocessor to
  reuse existing URL-mapped IRIs before falling back to generated IDs.

### Changed

- Bump package version to `8.0.17`.
- Sync release-facing documentation and indexes (`README.md`,
  `docs/INDEX.md`, `specs/INDEX.md`).

## 8.0.16 - 2026-04-17

### Fixed

- Validation: `schemaorg-grammar` range warnings now treat subclass values as
  valid when extracting issues (for example
  `Offer.priceSpecification -> UnitPriceSpecification` no longer emits
  `Schema.org range check: priceSpecification.`).
- Graph audit: schema-compliance issue extraction applies the same subclass
  range handling so audit output matches SDK validation behavior.

### Changed

- Add bundled schema.org subclass ontology resource used for subclass
  relationship checks during issue extraction.
- Add regression coverage for positive/negative
  `priceSpecification` range behavior and graph-audit case handling.
- Bump package version to `8.0.16`.
- Refresh lockfile metadata via `poetry lock --no-cache`.
- Sync release-facing documentation and indexes (`README.md`,
  `docs/INDEX.md`, `specs/INDEX.md`).

## 8.0.15 - 2026-04-13

### Changed

- Bump package version to `8.0.15`.
- Update `worph` dependency constraint to `>=0.1.11,<0.2.0`.
- Refresh lockfile metadata via `poetry lock --no-cache` (resolves `worph` to
  `0.1.11`).
- Sync release-facing documentation and indexes (`README.md`,
  `docs/INDEX.md`, `specs/INDEX.md`).

## 8.0.14 - 2026-04-11

### Fixed

- Structured-data ID normalization now recognizes `http://schema.org/url` in
  `_extract_url_any`, preventing numeric fallback IDs like `web-page-1` when
  URL-hash IDs should be generated.
- Structured-data helper parity improvements for schema-key handling:
  `_extract_name_any`, `_local_prop_name`, and `_is_jsonld_node` now support
  both `http://schema.org/*` and `https://schema.org/*` forms.

### Changed

- Add regression coverage for http/https schema-key parity in structured-data
  helper extraction and ID assignment paths.
- Add deterministic before/after fixture parity check to bound Phase 2 ID churn
  for schema-key normalization changes.
- Bump package version to `8.0.14`.
- Refresh lockfile metadata via `poetry lock --no-cache`.
- Sync release-facing documentation and indexes (`README.md`,
  `docs/INDEX.md`, `specs/INDEX.md`).

## 8.0.13 - 2026-04-11

### Changed

- Bump package version to `8.0.13`.
- Refresh lockfile metadata via `poetry lock --no-cache`.
- Sync release-facing documentation and indexes (`README.md`,
  `docs/INDEX.md`, `specs/INDEX.md`).

## 8.0.12 - 2026-04-11

### Changed

- Bump package version to `8.0.12`.
- Update `worph` dependency constraint to `>=0.1.10,<0.2.0`.
- Refresh lockfile metadata via `poetry lock --no-cache` (resolves `worph` to
  `0.1.10`).
- Sync release-facing documentation and indexes (`README.md`,
  `docs/INDEX.md`, `specs/INDEX.md`).

## 8.0.11 - 2026-04-11

### Changed

- Bump package version to `8.0.11`.
- Update `worph` dependency constraint to `>=0.1.9,<2.0.0`.
- Refresh lockfile metadata via `poetry lock` (resolves `worph` to `0.1.9`).
- Sync release-facing documentation and indexes (`README.md`,
  `docs/INDEX.md`, `specs/INDEX.md`).

## 8.0.10 - 2026-04-10

### Changed

- Bump package version to `8.0.10`.
- Refresh lockfile metadata via `poetry lock`.
- Sync release-facing documentation and indexes (`README.md`, `AGENTS.md`,
  `docs/INDEX.md`, `specs/INDEX.md`, `specs/versioning.md`).

## 8.0.5 - 2026-03-31

### Changed

- Dependencies: pin `advertools` to `ziodave/advertools@0f3597ce6a447ac0992ead4067a57cc7799c36c5` (includes recursive sitemap `request_headers` propagation fix).

### Fixed

- URL source: `SitemapUrlSource` now passes browser-like `request_headers` to `advertools.sitemap_to_df`, aligning sitemap discovery behavior with ingestion sources.

## 8.0.4 - 2026-03-26

### Fixed

- Loaders: enforce a hard wall-clock timeout on the Playwright render worker thread (2× browser timeout + 30 s); raises a retryable `LoaderRuntimeError` if Chromium becomes permanently unresponsive (stuck WebSocket, no CDP response).
- Loaders: render thread is now always a daemon thread so an abandoned timeout does not block process exit.

## 8.0.3 - 2026-03-26

### Fixed

- Engine: recover from `BrokenProcessPool` by recreating the morph-kgc pool instead of crashing.
- Protocol: use the correct `mapping_pool_size` variable when sizing the `ThreadPoolExecutor`.
- Protocol: cap postprocessor pool size at 75 % of `pool_size` (minimum 2) to avoid starving the main pool.

### Changed

- Logging: url-fetch and postprocessor concurrency levels are now logged at startup.

## 8.0.0 - 2026-03-20

### Breaking

- `kg_build` postprocessor subprocess entry points renamed:
  - `runner.py` → `oneshot.py`
  - `worker.py` → `persistent.py`
- `SubprocessPostprocessor` split into `OneshotPostprocessor` and `PersistentPostprocessor`; any host code referencing the old class name must be updated.
- `PostprocessorService` is now profile-agnostic; profile resolution no longer happens inside the service.
- `utils.get_me` / `utils.reset_me` module files renamed to `_get_me.py` / `_reset_me.py`; direct submodule imports (not recommended) must be updated.

### Added

- `ShaclValidationService` — runs SHACL validation in a dedicated process pool via `PreparedShaclValidator`, wired into `ProfileImportProtocol`.
- Separate pool-size settings for postprocessors and SHACL validation.
- In-process postprocessor runtime (`inprocess`) for single-process execution.
- SHACL process-pool queue-wait and execution-time tracking in timing logs.
- `morph_kgc` subprocess pool for true RML-mapping parallelism, bypassing `pyparsing` lock contention and the GIL.
  - Configurable pool size via `morph_kgc_pool_size` / `MORPH_KGC_POOL_SIZE`.
  - Subprocess queue-wait tracked separately in timing logs.
- `PostprocessorResult` dataclass — replaces implicit tuple return from postprocessing stage.
- `ImportAnnotationPostprocessor` and `RootIdReconcilerPostprocessor` extracted as named processors.
- `first_level_subjects` graph utility helper.
- Slice verification tooling extended with `run_slice_smoke_imports.py` and `run_slice_tests.py`.

### Changed

- Postprocessors reorganised into `postprocessors/` subpackage (`processors/`, `PostprocessorService`, loader helpers).
- `ProfileImportProtocol.__init__` decomposed into focused `_init_*` factory methods; class surface significantly reduced.
- `morph_kgc` RML mapping stage runs in subprocess pool instead of a thread executor.
- SHACL validation and postprocessors offloaded to dedicated thread/process pools; ingestion runs in an executor to avoid blocking the event loop.
- Persistent `ApiClient` reused across requests instead of one per graph; `ApiClient` is closed on protocol shutdown.
- Lazy-export guards remapped to modules with real third-party dependencies so `ModuleNotFoundError` fires correctly when an extra is absent.
- `python-liquid` added to the `workflow` extra (required by `graph.ttl_liquid`).

## 7.0.0 - 2026-03-15

### Breaking

- `wordlift-sdk` now ships as a lean base package plus optional extras under the
  same `wordlift_sdk` import namespace.

### Added

- Add reusable SHACL preparation/runtime APIs:
  - `wordlift_sdk.validation.prepare_shapes(...)`
  - `wordlift_sdk.validation.PreparedShaclValidator`
- Add direct schema-compliance validation of prebuilt per-URL graphs:
  - `wordlift_sdk.graph.audit.kpis.SchemaComplianceKpi.collect_prebuilt(...)`
- Add counts-only schema-compliance mode:
  - `SchemaComplianceKpi(..., include_issue_details=False)`
- Add slice verification tooling and CI coverage:
  - `tests/tools/run_slice_smoke_imports.py`
  - `tests/tools/run_slice_tests.py`
  - `tests/tools/check_missing_extra_hints.py`

### Changed

- Graph-audit rich-snippets and schema-compliance KPIs now share the same SHACL
  validation path instead of running duplicate full validations.
- Schema-compliance validator/shapes are now initialized once per KPI instance
  and reused across calls.
- Validation helpers `validate_file(...)` and `validate_jsonld_from_url(...)`
  now run through the reusable prepared-validator path.

## 6.8.1 - 2026-03-06

### Added

- Add source-only ingestion discovery API:
  - `wordlift_sdk.ingestion.resolve_ingestion_source_items(...)`
  - returns resolved `SourceItem` records plus machine-parseable discovery
    events, reusing existing ingestion resolver/source registries and URL regex
    filtering semantics.
- Add SDK ingestion-based structured-data inventory API:
  - `wordlift_sdk.ingestion.create_structured_data_inventory_from_ingestion(...)`
  - builds inventory rows (`url`, FAQ flags, detected schema types, combined
    JSON-LD graph) from shared ingestion source+loader configuration.
  - accepts optional `on_progress(payload)` callback with
    `inventory.progress.started|updated|completed` events for host-rendered
    progress UX (for example worai CLI progress bars).
- Add progress callback support to ingestion-backed local type classification:
  - `wordlift_sdk.ingestion.create_type_classification_csv_from_ingestion(...)`
  - accepts optional `on_progress(payload)` callback with
    `type_classification.progress.started|updated|completed` events.
  - failure updates emit `error_type` and `error_message` metadata before
    re-raising extraction/CLI errors.

### Changed

- Structured-data inventory ingestion now avoids duplicate source traversal:
  source resolution runs once, and inventory ingestion reuses the resolved item
  list instead of triggering a second source pass.
- `inventory.progress.updated` events now begin during ingestion via
  `ingest.item_loaded`/`ingest.item_failed` mapping, so host CLIs no longer
  stay at `0/N` until ingestion completes.

## 6.6.5 - 2026-03-04

### Fixed

- Enforce sitemap URL scoping in graph-sync URL bridging before
  `NewOrChangedUrlSource` GraphQL lookup so out-of-scope URLs are excluded from
  `new_or_changed` lookup/import requests.

### Changed

- `URL_REGEX` and sitemap alias (`SITEMAP_URL_PATTERN`) behavior is now
  consistently enforced in both ingestion orchestrator and graph-sync source
  selection paths.
- Added graph-sync regression tests for full URL regex, path-style alias regex,
  and no-filter sitemap behavior.

## 6.6.3 - 2026-03-04

### Changed

- `kg_build` callback canonical ID generation now runs after profile
  postprocessors so postprocessor-minted IDs are canonicalized in the final
  graph before sync patching.
- Added regression coverage for callback graphs where postprocessors mint
  `/articles/...` roots and fragment offer IDs (for example
  `#aggregate-offer-*`), ensuring final patched IDs use canonical dataset paths.

## 6.6.1 - 2026-02-27

### Changed

- Regenerate `poetry.lock` after adding `trafilatura` so CI and tag-based PyPI
  publish workflows install from an up-to-date lock file.

## 6.6.0 - 2026-02-27

### Added

- Add shared local agent CLI module:
  - `wordlift_sdk.agent_cli.LocalAgentCliRunner`
  - non-interactive local CLI execution for `claude|codex|gemini`
  - auto-selection order when unspecified: `claude` -> `codex` -> `gemini`.
- Add ingestion-backed type classification export API:
  - `wordlift_sdk.ingestion.create_type_classification_csv_from_ingestion(...)`
  - output columns: `url,main_type,additional_types,explanation`
  - markdown body extraction via `trafilatura`.

### Changed

- Add global ingestion URL filtering via `URL_REGEX` across all ingestion
  sources (`urls|sitemap|sheets|local`) before loader execution.
- Deprecate `SITEMAP_URL_PATTERN`; for sitemap sources it is now treated as an
  alias of `URL_REGEX` when `URL_REGEX` is unset.
- Documentation/spec indices and ingestion pipeline docs updated for the new
  URL filter contract and local agent classification workflow.

## 6.5.0 - 2026-02-26

### Added

- Add reusable Google Search Console canonical-selection API:
  - `create_canonical_csv_from_gsc_impressions(...)`
  - interval parsing helper `parse_interval_to_date_range("XX[d|w|m]")`
  - credential loaders for service-account and authorized-user OAuth token files.
- Add shared adaptive concurrency controller:
  - `wordlift_sdk.utils.auto_concurrency.AutoConcurrencyController`
- Add internal/client implementation specs for GSC canonical selection:
  - `specs/GSC_CANONICAL_SELECTION.md`
  - `specs/INDEX.md`

### Changed

- `structured_data.batch` now reuses shared adaptive concurrency policy from
  `wordlift_sdk.utils.auto_concurrency`.
- GSC canonical selection uses `concurrency="N|auto"` as the public concurrency
  input.
- Documentation/status sync for new GSC canonical API and specs index.

## 6.3.0 - 2026-02-25

### Added

- `kg_build` existing-entity URL lookup now loads `seovoc:importHash` and propagates it through URL handlers into protocol callback processing.
- Added `import_hash_mode` / `IMPORT_HASH_MODE` runtime control for graph patching (`on|write|off`).

### Changed

- `kg_build` per-node import hash computation is sibling-aware within the dataset graph snapshot and continues excluding `seovoc:importHash` from hash input.
- `kg_build` source annotation now targets first-level dataset IDs (`/<dataset>/<bucket>/<id>`) for `seovoc:source = "web-page-import"` instead of annotating all URI subjects.

## 6.2.0 - 2026-02-25

### Breaking

- `kg_build` validation toggle `shacl_validate_sync` / `SHACL_VALIDATE_SYNC` is removed; validation behavior is now controlled only by `shacl_validate_mode`.
- `kg_build` validation mode value `strict` is replaced by `fail` (`off|warn|fail`).
- `kg_build` setting `shacl_shape_specs` / `SHACL_SHAPE_SPECS` is removed in favor of resolver-aligned shape inputs (`shacl_builtin_shapes`, `shacl_exclude_builtin_shapes`, `shacl_extra_shapes`).

### Changed

- `kg_build` SHACL validation now resolves shape specs via `resolve_shape_specs(...)` using bundled include/exclude lists plus local/remote overlays.
- `kg_build` progress/KPI callback payload schema remains unchanged; only validation mode/settings semantics were updated.

## 6.1.0 - 2026-02-25

### Added

- Add SDK-level validation shape composition helper `resolve_shape_specs(...)` to support bundled-shape allowlist/denylist plus extra local/remote SHACL overlays without duplicating validator logic in host tools.
- Add structured SHACL issue helpers (`ValidationIssue`, `extract_validation_issues`, `filter_validation_issues`) with stable `rule_id`/`rule_set` fields for host-side UX/CLI layers.

### Changed

- Extend SHACL shape loading to accept additional remote shape URLs in addition to local files and bundled resources.
- Document validation composition and issue-filtering as API-first SDK contracts (`README`, `docs/validation.md`, `specs/validation.md`, and index/status docs).

## 6.0.6 - 2026-02-25

### Changed

- Fix Playwright ingestion failures in async workflow by avoiding Sync API execution inside active asyncio loops; preserve detailed ingestion diagnostics.
- Update `IngestionWebPageScrapeUrlHandler` error surfacing to append parseable, truncated diagnostics from `ingest.item_failed.meta` (phase, root cause type/message, url, wait policy, timeout, headless) while preserving existing code/message text.
- Playwright ingestion default navigation wait policy is now `domcontentloaded` (was `networkidle`) to reduce timeout failures on long-polling pages.
- Playwright browser navigation timeouts now fall back to returning partial page content (`page.content()`) instead of failing ingestion immediately.
- `HtmlConverter` now strips default XHTML `xmlns` declarations from converted output so unprefixed XPath selectors (for example `.//div`, `.//h1`, `.//title`) work against `__XHTML__` sources.
- `kg_build` static template bootstrap is now concurrency-safe in cloud runs: static templates are patched once per run and `on_progress` emits a single `kind=static_templates` startup payload.
- `kg_build` debug-cloud callback artifacts now also persist source HTML/XHTML snapshots per URL (`<sha256(url)>.html/.xhtml`) in addition to graph Turtle files.

## 6.0.1 - 2026-02-24

### Changed

- Improve Playwright ingestion diagnostics by surfacing root cause details in ingest.item_failed.meta while preserving existing error codes/messages.

## 6.0.0 - 2026-02-24

### Breaking

- Canonical worai execution path is now `wordlift_sdk.kg_build.cloud_flow.run_cloud_workflow` only.
- `run_cloud_workflow` source selection now requires exactly one explicit source mode:
  - `urls`
  - `sitemap_url` (optional `sitemap_url_pattern`)
  - `sheets_url` + `sheets_name`
- SDK default postprocessor runtime is now `persistent` (previously `oneshot`).
- Legacy ingestion resolver fallback naming is removed:
  - no fallback from `WEB_PAGE_IMPORT_MODE` to loader
  - no fallback from `WEB_PAGE_IMPORT_TIMEOUT` to timeout
  - `INGEST_SOURCE` and `INGEST_LOADER` are now required for ingestion resolution.

### Added

- Canonical-path conformance coverage for `run_cloud_workflow` across `urls`, `sitemap_url` (+ pattern), and `sheets` source modes.
- Source/loader matrix conformance tests across `INGEST_SOURCE` (`urls|sitemap|sheets`) and loader set (`simple|proxy|playwright|premium_scraper|web_scrape_api|passthrough`).
- Added `docs/worai_sdk_integration_contract_v6.md` and packaged docs/changelog artifacts for version-locked SDK distribution via PyPI.

### Deprecation Window

- Legacy non-canonical orchestration behavior is deprecated as of `6.0.0` on February 24, 2026.
- Final removal window closes with `7.0.0` on or before June 30, 2026.

### Migration

- See `docs/kg_build_cloud_workflow_migration.md` for migration steps to canonical `run_cloud_workflow`.

## 5.4.1 - 2026-02-24

### Changed

- `kg_build` strict SHACL mode now emits failing `on_progress` payloads before raising, so graph/static-template failure context is available in telemetry while still stopping the strict sync path.
- Final `on_kpi` payload now uses `validation: null` when SHACL sync validation is disabled.

### Compatibility

- Legacy `on_info` callback support is unchanged and coexists with `on_progress` and `on_kpi`.

## 5.4.0 - 2026-02-24

### Added

- Added optional SHACL validation during `kg_build` graph sync (per graph) controlled by profile settings:
  - `shacl_validate_sync` / `SHACL_VALIDATE_SYNC`
  - `shacl_validate_mode` / `SHACL_VALIDATE_MODE` (`warn|strict`)
  - `shacl_shape_specs` / `SHACL_SHAPE_SPECS`
- Added in-run progress streaming hook on cloud workflow:
  - `run_cloud_workflow(..., on_progress=...)`
  - emits per-graph payloads with graph metrics and validation summary (when enabled).

### Changed

- `kg_build` KPI payload now includes validation aggregates with clear pass/fail naming:
  - `validation.total`
  - `validation.pass`
  - `validation.fail`
  - `validation.warnings.{count,sources}`
  - `validation.errors.{count,sources}`

## 5.3.1 - 2026-02-24

### Added

- Added `kg_build` run-level sync KPI aggregation for dataset-scoped entities patched during static template and callback graph writes:
  - `totals.total_entities`
  - `totals.type_assertions_total`
  - `totals.property_assertions_total`
  - `entities_by_type`
  - `properties_by_predicate`
- Added `ProfileImportProtocol.get_kpi_summary()` for direct protocol consumers.
- Added optional `on_kpi` callback argument to `run_cloud_workflow(...)` to emit a single end-of-run KPI payload.

### Changed

- `run_cloud_workflow(..., on_kpi=...)` now emits KPI summaries in both successful and failed runs (failed runs may emit partial aggregates).

## 5.3.0 - 2026-02-23

### Changed

- `kg_build` callback graph source annotation now sets `seovoc:source = "web-page-import"` on all URI-subject entities produced in the current callback payload, instead of only the root WebPage entity.
- Existing root annotation behavior is preserved as part of the broader URI-subject annotation pass; blank-node subjects remain excluded.

### Added

- Protocol regression coverage for source annotation on root and non-root entities, callback graphs without `WebPage`, and blank-node exclusion.

### Migration

- To backfill legacy entities that were previously patched without `seovoc:source`, re-run import/overwrite so entities are re-patched with the new annotation behavior.

## 5.2.1 - 2026-02-22

### Fixed

- `kg_build` exports inheritance now propagates `_base` manifests for graph-sync static template rendering when exports are defined at profile root (`profiles/_base/exports.toml(.j2|.liquid)`) with deterministic `_base` -> selected override precedence.
- Missing export-key template failures now include profile-aware lookup diagnostics (active profile, searched exports paths, loaded exports files, and `_base` load status).

### Added

- Regression coverage for `_base`-only exports inheritance, empty selected exports fallback, selected-key override precedence, and missing-export diagnostic failures.

## 5.2.0 - 2026-02-22

### Changed

- Standardized `kg_build` profile inheritance/override semantics across runtime settings and profile assets:
  - `postprocessor_runtime`: `profiles.<selected>` overrides `_base`, then SDK default.
  - `postprocessors.toml`: selected profile manifest is exclusive when present, else `_base`, else none.
  - templates and mappings: `_base` + selected path overlays with selected-file precedence by relative path.
  - exports: `_base` + selected key merge with selected key override.
- Added deterministic profile-resolution observability logs for effective runtime, selected postprocessor manifest, template/export merge summaries, and effective mapping configuration.

### Added

- Regression coverage for runtime inheritance, postprocessor manifest precedence, template/file overrides, exports key overrides, mappings inheritance/override behavior, and profile-specific backward compatibility.

## 5.1.2 - 2026-02-22

### Fixed

- Ingestion resolver now bypasses legacy `SHEETS_*` completeness validation when `INGEST_SOURCE` is explicitly set to a non-`sheets` source (for example `sitemap` or `urls`), preventing false `INGEST_SRC_SHEETS_CONFIG_INVALID` failures.
- Preserved strict sheets validation for explicit `INGEST_SOURCE=sheets` and auto/legacy source resolution.

### Added

- Resolver regression tests covering explicit non-sheets source bypass behavior and auto/sheets validation paths.

## 5.1.1 - 2026-02-20

### Breaking

- `kg_build` postprocessor context contract now exposes auth via `context.account_key` and no longer injects credentials into `context.account.key`.
- `context.settings` has been removed from postprocessor context. Use `context.profile["settings"]` instead.

### Fixed

- Ensured `kg_build` postprocessor context always carries runtime auth in `context.account_key` (resolved from profile/runtime config) and fails fast before processor execution when missing.
- Preserved full resolved/interpolated profile payload in postprocessor context (`context.profile`) across oneshot and persistent runtimes.
- Kept API base URL fallback on `context.profile["settings"]["api_url"]` with default `https://api.wordlift.io`.
- Redacted postprocessor credential fields from preserved debug payload artifacts (`output/postprocessor_debug/**/context.json`) to prevent secret leakage.

### Added

- Unit and integration coverage for postprocessor `account_key` propagation, profile-payload propagation, runner context reconstruction, fail-fast missing-key behavior, and debug-payload secret redaction/log non-leak assertions.

## 5.0.0 - 2026-02-19

### Breaking

- Introduced a formal 2-axis ingestion model in SDK:
  - source axis (`INGEST_SOURCE`)
  - loader axis (`INGEST_LOADER`)
- Global default loader is now `web_scrape_api`.
- Added deterministic source auto-priority (`URLS > SITEMAP_URL > SHEETS_* > local`).
- Added explicit passthrough precedence rule for embedded HTML (`INGEST_PASSTHROUGH_WHEN_HTML=true`).

### Added

- New ingestion module: `wordlift_sdk.ingestion`
  - adapter contracts (`SourceAdapter`, `LoaderAdapter`)
  - shared models (`SourceItem`, `LoadedPage`)
  - source/loader registries and orchestrator
  - source adapters (`urls`, `sitemap`, `sheets`, `local`)
  - loader adapters (`simple`, `proxy`, `playwright`, `premium_scraper`, `web_scrape_api`, `passthrough`)
- Structured, machine-parseable warnings/events and typed config/runtime errors.
- Compatibility mapping and alias support:
  - `WEB_PAGE_IMPORT_MODE`: `default -> web_scrape_api`, `proxy -> proxy`, `premium_scraper -> premium_scraper`
  - source alias `debug-cloud <-> local`
- New ingestion docs/specs and contract tests.

### Changed

- `ApplicationContainer.create_url_source()` now resolves source selection through the ingestion resolver/registry bridge.
- `KgBuildApplicationContainer` web-page scrape path now bridges through ingestion execution while preserving protocol callback behavior.

## 4.0.2 - 2026-02-19

### Fixed

- Refreshed `poetry.lock` to use `virtualenv==20.38.0`, resolving GitHub Actions publish failures caused by unavailable `virtualenv==20.37.0` candidates.

## 4.0.1 - 2026-02-19

### Fixed

- Replaced private `pydantic_core._pydantic_core.ValidationError` retry exception references with the public `pydantic_core.ValidationError` path for Python 3.14 warning compatibility.

## 3.10.0 - 2026-02-18

### Fixed

- Hardened `HtmlConverter` sanitation for XML 1.0 safety in XPath materialization:
  - removes comment/processing-instruction nodes that can produce XML-invalid tokens
  - validates serialized XHTML with `ElementTree.fromstring()`
  - runs strict fallback sanitation on parse failures
  - raises context-rich line/column errors if output remains invalid

### Added

- Unit coverage for XML-invalid token sanitation in converter output.
- Integration coverage for XPath materialization using converter-sanitized XHTML with invalid-token input patterns.

## 3.9.0 - 2026-02-18

### Fixed

- Sanitized XHTML namespace safety in `HtmlConverter` to prevent
  `xml.etree.ElementTree.ParseError: unbound prefix` during `morph-kgc`
  XPath materialization:
  - undeclared prefixed tag names are rewritten to local names
  - undeclared prefixed attributes are removed
  - declared prefixes and `xml:*` attributes are preserved

### Added

- Unit coverage for undeclared-prefix sanitation in `HtmlConverter`.
- Integration-style coverage validating `__XHTML__~xpath` materialization with
  converter-sanitized XHTML containing undeclared prefixes.

## 3.6.0 - 2026-02-14

### Changed

- Stopped injecting SDK package paths into postprocessor subprocess `PYTHONPATH`.
- `kg_build` postprocessors now run with inherited environment only, requiring
  configured interpreters to resolve their own dependencies.

### Added

- Added postprocessor contract test coverage to assert no `PYTHONPATH`
  environment override is passed to subprocess execution.

## 3.4.0 - 2026-02-12

### Changed

- Restored `kg_build` URL-handler parity with the legacy workflow by executing
  `WebPageImportUrlHandler` plus optional `SearchConsoleUrlHandler` when
  `GOOGLE_SEARCH_CONSOLE` is enabled (default `True`).

### Added

- Added `kg_build` container tests validating:
  - Search Console handler is included by default.
  - Search Console handler is skipped when `GOOGLE_SEARCH_CONSOLE=False`.
  - `KgBuildApplicationContainer` still passes the configured protocol callback
    to `WebPageImportUrlHandler`.

## 3.3.0 - 2026-02-12

### Breaking

- Integrated `wordlift_sdk.kg_build` as the SDK-owned profile pipeline and removed candidate naming/API aliases from the public module surface.
- Enforced hard cutover to manifest-based postprocessor orchestration only; legacy `.py` and `*.command.toml` discovery is not supported.

### Added

- Included `wordlift_sdk.kg_build` package modules for profile config loading, cloud workflow orchestration, callback protocol, ID policy/allocation, YARRRML validation, and postprocessor subprocess execution.
- Added SDK docs/specs for profile runtime contracts:
  - `docs/CUSTOMER_PROJECT_CONTRACT.md`
  - `specs/PROFILE_CONFIG.md`
  - `specs/PIPELINE_ARCHITECTURE.md`
- Added dedicated postprocessor contract tests for:
  - base + profile manifest merge ordering
  - subprocess execution
  - N-Quads input/output exchange
  - fail-fast behavior
  - `enabled`, `python`, `timeout_seconds`, `keep_temp_on_error`
- Added direct dependency `jinja2` for Jinja-based KG template rendering.

## 3.2.0 - 2026-02-11

### Breaking

- Refactored structured data materialization to a generic, mapping-preserving pipeline.
- Removed legacy `yarrrml-parser` transpilation from execution path; YARRRML now runs directly through `morph-kgc` native support.
- Removed specialized review-centric behavior from core pipeline execution, including implicit `Review`/`Thing` coercions and review-specific postprocessing hooks.
- Removed `target_type` from `MaterializationPipeline.normalize(...)`, `MaterializationPipeline.postprocess(...)`, and `MaterializationPipeline.run(...)`.
- Removed deprecated `target_type` handling from generic `postprocess_jsonld(...)`.

### Added

- Runtime token replacement before direct materialization execution:
  - `__XHTML__` -> local XHTML source path
  - `__URL__` -> canonical URL resolved from `response.web_page.url` then explicit `url`
  - `__ID__` -> entity IRI resolved from `response.id`
- Strict URL token mode (`strict_url_token=True`) to fail on unresolved `__URL__` tokens.
- Fail-closed ID token handling when `__ID__` is present and unresolved.
- Explicit mapping error categories for malformed YARRRML and unsupported XPath/function constructs.

### Rationale

The SDK core now behaves as a reusable materialization engine for customer-authored mappings, without project-specific semantic assumptions.
