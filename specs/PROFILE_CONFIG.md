# Profile Config Spec

## Purpose

Define a profile-first runtime configuration model for cloud mapping execution.

This model is project-agnostic and does not encode country-specific assumptions.

## Principles

1. Profiles are the primary unit of configuration.
2. `_base` provides inherited defaults.
3. Secrets are injected via environment interpolation (`${ENV_VAR}`).
4. Mapping selection can be URL-routed.
5. Routing is optional; a default mapping is implicitly applied.
6. Postprocessors are loaded from profile manifests.
7. Runtime keys are lowercase in TOML and may fallback to uppercase environment variables.

## Config Shape (TOML)

```toml
[profiles._base]
api_key = "${WORDLIFT_API_KEY_DEFAULT}"
strict_mapping = true
mapping = "default.yarrrml"
mapping_mode = "xpath"
api_url = "${API_URL}"
concurrency = "${CONCURRENCY}"
overwrite = "${OVERWRITE}"
urls = "${URLS}"
sitemap_url = "${SITEMAP_URL}"
sitemap_url_pattern = "${SITEMAP_URL_PATTERN}"
sheets_url = "${SHEETS_URL}"
sheets_name = "${SHEETS_NAME}"
sheets_service_account = "${SHEETS_SERVICE_ACCOUNT}"
web_page_import_write_strategy = "${WEB_PAGE_IMPORT_WRITE_STRATEGY}"
web_page_types = "${WEB_PAGE_TYPES}"
embedding_properties = "${EMBEDDING_PROPERTIES}"
ingest_loader = "${INGEST_LOADER}"
web_page_import_render_js = "${WEB_PAGE_IMPORT_RENDER_JS}"
web_page_import_wait_for = "${WEB_PAGE_IMPORT_WAIT_FOR}"
web_page_import_country_code = "${WEB_PAGE_IMPORT_COUNTRY_CODE}"
web_page_import_premium_proxy = "${WEB_PAGE_IMPORT_PREMIUM_PROXY}"
web_page_import_block_ads = "${WEB_PAGE_IMPORT_BLOCK_ADS}"
ingest_timeout_ms = "${INGEST_TIMEOUT_MS}"
google_search_console = "${GOOGLE_SEARCH_CONSOLE}"
service_account_file = "${SERVICE_ACCOUNT_FILE}"
materialization_backend = "${MATERIALIZATION_BACKEND}" # optional: morph|worph

[profiles.sample_profile]
inherit = "_base"
api_key = "${WORDLIFT_API_KEY_SAMPLE_PROFILE}"
templates_dir = "profiles/sample_profile/templates"   # optional
mappings_dir = "profiles/sample_profile/mappings"      # optional

[[profiles.sample_profile.mappings]]
pattern = "^/products/.*$"
mapping = "product.yarrrml"

[[profiles.sample_profile.mappings]]
pattern = "^/videos/.*$"
mapping = "video.yarrrml"
```

## Defaults

If omitted:

- `inherit`: defaults to `_base` (except profile `_base` itself).
- `mapping`: resolves `selected -> _base -> "default.yarrrml"`.
- `templates_dir`: resolves `selected -> _base -> profiles/<profile_name>/templates`.
- `mappings_dir`: resolves `selected -> _base -> profiles/<profile_name>/mappings`.
- `mapping_mode`: defaults to `xpath` and currently only `xpath` is valid.

Runtime key fallback:

- For lowercase runtime key `x`, fallback env var is `X` (uppercase), if supported by loader.
- `api_url` special default: `API_URL` env var or `"https://api.wordlift.io"`.
- `urls` default source is env `URLS` when not explicitly set.

Env-fallback runtime keys currently supported:

- `api_url`
- `sitemap_url`
- `sitemap_url_pattern`
- `sheets_url`
- `sheets_name`
- `sheets_service_account`
- `urls`
- `overwrite`
- `concurrency`
- `web_page_import_write_strategy`
- `web_page_types`
- `embedding_properties`
- `ingest_loader`
- `web_page_import_render_js`
- `web_page_import_wait_for`
- `web_page_import_country_code`
- `web_page_import_premium_proxy`
- `web_page_import_block_ads`
- `ingest_timeout_ms`
- `google_search_console`
- `service_account_file`
- `postprocessor_runtime`
- `materialization_backend`

## Mapping Routing

`profiles.<name>.mappings` is an ordered list; first regex match wins.

Default behavior:

- If `profiles.<name>.mappings` is missing, runtime behaves as:
  - `pattern = ".*"`, `mapping = "default.yarrrml"`
- If present but no catch-all route exists, runtime appends:
  - `pattern = ".*"`, `mapping = "default.yarrrml"`

Mapping paths are resolved relative to `mappings_dir` unless absolute.

Mapping file discovery also applies `_base` + selected overlay by relative path:

- lookup order for relative mapping files: `profiles/<profile>/mappings` first, then `profiles/_base/mappings`
- same relative path in selected profile overrides `_base`
- route evaluation remains ordered and deterministic; first matching regex wins

## Inheritance

Resolution model:

1. Resolve parent chain recursively.
2. Merge parent -> child (child overrides).
3. Detect and fail on inheritance cycles with explicit chain in error.

## Environment Interpolation

Supported value format:

- `${ENV_VAR_NAME}`

Resolution rules:

1. Apply interpolation after inheritance merge.
2. If `strict_mapping = true`, missing env values must fail fast.
3. `load_profile_config(path, profile="<name>")` resolves only the selected
   profile (after merging its ancestors). Other profiles are not interpolated,
   type-checked or validated, so an unset `${ENV_VAR}` used only by another
   profile does not fail the load. Without `profile`, every profile is
   resolved, as before.

## Postprocessors

Postprocessor loading is manifest-based.

Expected behavior:

1. If `profiles/<profile>/postprocessors.toml` exists, use it exclusively.
2. Else if `profiles/_base/postprocessors.toml` exists, use `_base`.
3. Else load no postprocessors.
4. Apply resolved processors to RDFLib graph after mapping materialization.
5. Graph postprocessing is part of runtime flow; no config toggle is required to disable it.
6. Manifest contract:
   - top-level optional defaults: `python`, `timeout_seconds`, `enabled`, `keep_temp_on_error`
   - entries are `[[postprocessors]]` tables
   - required entry field: `class = "package.module:ClassName"`
   - optional per-entry overrides: `python`, `timeout_seconds`, `enabled`, `keep_temp_on_error`
7. Runtime execution contract:
   - each entry runs in subprocess using configured interpreter (`python`)
   - runtime mode resolves as:
     - `profiles.<selected>.postprocessor_runtime`
     - `profiles._base.postprocessor_runtime`
     - SDK default `persistent`
     - `oneshot`: start `postprocessor_runner` on each callback invocation
     - `persistent`: keep one `postprocessor_worker` process per class for protocol lifetime
   - postprocessor method contract:
     - implement `process_graph(self, graph, context)`
     - return `Graph`, `None`, or an awaitable resolving to `Graph | None`
     - awaitables are executed in the worker process event loop boundary
   - persistent worker execution is serialized per worker instance (single in-flight job per class instance)
   - subprocesses inherit parent environment without SDK `PYTHONPATH` injection
   - input graph/output graph are exchanged via N-Quads temp files
   - context is exchanged via JSON temp file
   - workflow fails fast on first postprocessor failure

Current shared/base chain:

- project-defined classes loaded from manifest `[[postprocessors]]` entries.
- no customer-specific classes are bundled by the SDK.

Example manifest:

```toml
python = "./.venv/bin/python"
timeout_seconds = 120

[[postprocessors]]
class = "my_project.postprocessors.pricing:PricingPostprocessor"
```

Canonical ID generation is a built-in core step and is not configured as a drop-in postprocessor.

Postprocessor `context` includes:

- `profile_name`
- `url`
- `profile` (resolved/interpolated profile object including inherited/custom keys)
- `account` (`dataset_uri`, `country_code`; clean API account object shape)
- `account_key` (runtime API key; required before postprocessor execution)
- `exports`
- `response`
- `existing_web_page_id`
- `ids` (canonical ID allocator helper)

### Optional Rules Dataset Convention

Projects may define their own rules datasets and consume them in custom
manifest postprocessors.
The SDK does not prescribe rule-table names, columns, or matching semantics.

## RDF Templates

Profile templates are resolved using `_base` + selected overlay and rendered/parsed as RDF using any RDFLib-supported format.

Current convention:

- one template file per static entity
- deterministic lexical ordering with numeric prefixes (for example `1_organization.ttl.j2`, `2_website.rdf.j2`)
- Jinja templates (`*.j2`), Liquid templates (`*.liquid`), and static RDF files are supported
- RDF format is inferred from file extension (or extension before `.j2` / `.liquid`) and parsed with RDFLib
- runtime context includes `account` and `dataset_uri` (from `/me`), so templates should use `{{ dataset_uri }}` for dataset-bound IRIs
- source overlay is path-based: same relative template path in selected profile overrides `_base`

Sidecar exports:

- profiles may define exports in either profile root or templates directories:
- `profiles/_base/exports.toml(.j2|.liquid)` and/or `profiles/<name>/exports.toml(.j2|.liquid)`
- `profiles/_base/templates/exports.toml(.j2|.liquid)` and/or `profiles/<name>/templates/exports.toml(.j2|.liquid)` (backward compatible)
- final exports are injected into mapping template context as `exports`
- exports are also available in entity template context (`templates_dir`) to keep shared identifiers in one source
- mapping templates can reference values like `{{ exports.organization_iri }}`
- merge semantics are key-based and deterministic: `_base` loads first, selected profile loads second, selected keys override `_base` keys

## Non-Goals

This spec does not define:

- converter-specific rule file wiring in `worai.toml`
- country-specific profile semantics
- static list-based postprocessor orchestration

## Implementation Notes

Reference implementation lives in:

- `wordlift_sdk/kg_build/config/loader.py`

Public import path:

- `wordlift_sdk.kg_build.config`

Current implementation keeps XHTML placeholder fixed as `__XHTML__` and does not expose customization.
