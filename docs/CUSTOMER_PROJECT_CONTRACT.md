# Shared SDK Customer Project Contract

Use this contract when running a shared SDK-based profile workflow across multiple customer repositories.

## Goal

Keep `wordlift_sdk.kg_build` as a reusable engine while each customer repo provides only profile config, mappings, templates, and postprocessors.

## Runtime Model

- The workflow runs in one Python environment.
- The customer repository is the runtime project context.
- Paths are resolved from the current working directory (`cwd`) unless absolute paths are provided.

Run from project root with your host workflow command.

## Required Project Layout

Each customer repo must provide:

```text
worai.toml
profiles/
  _base/
    postprocessors.toml   # optional
  <profile_name>/
    mappings/
    templates/
    postprocessors.toml   # optional
```

Optional exports manifests for template/mapping rendering can be declared in either:

- `profiles/_base/exports.toml(.j2|.liquid)` and `profiles/<profile>/exports.toml(.j2|.liquid)`
- `profiles/_base/templates/exports.toml(.j2|.liquid)` and `profiles/<profile>/templates/exports.toml(.j2|.liquid)` (backward compatible)

Merge order is deterministic: `_base` first, selected profile second, selected keys override `_base`.

Minimum profile requirements:

- `api_key` (direct or env interpolation)
- `sheets_service_account` (JSON string or file path)
- Source definition:
- `urls` list, or
- `sheets_url` + `sheets_name`

## Postprocessor Loading Contract

Execution order:

1. entries from `profiles/<profile>/postprocessors.toml` when present
2. otherwise entries from `profiles/_base/postprocessors.toml`
3. built-in core ID canonicalization runs after profile postprocessors

Manifest contract:

- top-level defaults are optional:
  - `python = "./.venv/bin/python"`
  - `timeout_seconds = 120`
  - `enabled = true`
  - `keep_temp_on_error = false`
- each entry is a `[[postprocessors]]` table:
  - required: `class = "package.module:ClassName"`
  - optional overrides: `python`, `timeout_seconds`, `enabled`, `keep_temp_on_error`
- list order inside the chosen manifest is execution order.
- on failure, workflow fails fast.

Execution contract:

- `wordlift_sdk.kg_build` runs each class in a subprocess.
- runtime mode resolves by profile inheritance:
  - `profiles.<profile>.postprocessor_runtime`
  - `profiles._base.postprocessor_runtime`
  - SDK default `persistent`
  - `oneshot`: one subprocess invocation per callback
  - `persistent`: one long-lived subprocess worker per class reused across callbacks
- class method contract:
  - implement `process_graph(self, graph, context)`
  - return `Graph`, `None`, or an awaitable resolving to `Graph | None`
  - in persistent mode, each worker instance handles one in-flight job at a time
- working directory is repo root.
- subprocesses inherit the parent environment as-is; SDK does not inject or rewrite
  `PYTHONPATH`. The one addition is `WORDLIFT_POSTPROCESSOR_LOG_LEVEL` (the parent's
  root log level, unless already set).
- logging: a worker configures the root logger at that level, writing
  `LEVEL logger: message` lines to stderr. The parent drains each worker's stderr
  on a thread and re-logs every line under the original logger name and level, so
  `logging.getLogger(__name__).warning(...)` in a postprocessor appears in the sync
  log. Other stderr output (tracebacks, `warnings`) is relayed under
  `wordlift_sdk.kg_build.postprocessors.worker`, prefixed with the class path.
  `oneshot` relays on success; on failure stderr is in the raised error.
  Workers must not print to stdout: it carries the job protocol.
- graph exchange uses temp files in N-Quads:
  - input: `input_graph.nq`
  - output: `output_graph.nq`
- context exchange uses temp JSON file (`context.json`) with:
  - `profile_name`, `url`
  - `dataset_uri`, `country_code`, `account_key` (when configured)
  - `exports`, `profile` (resolved/interpolated; `profile.settings.api_url` defaults to `https://api.wordlift.io`)
  - `existing_web_page_id`, `response.id`, `response.web_page.url`, `response.web_page.html`

For `kg_build`, page retrieval uses `WebPageScrapeApi`; the SDK host code injects
`response.id` from `existing_web_page_id` when present to preserve `__ID__` token
compatibility in materialization and postprocessor context.
Before patching, callback graph URI subjects are annotated with
`seovoc:source "web-page-import"`; blank-node subjects are intentionally skipped.

## Dependency Contract

Postprocessor classes are imported in the interpreter configured by manifest `python` (or its default). That interpreter must include every imported package.

Recommended patterns:

1. Use repo-local `.venv/bin/python` in manifest defaults for customer-specific dependencies.
2. Publish shared processors in a reusable package and install it in the workflow interpreter.
3. Avoid customer-specific imports from unrelated repos.

## Compatibility Checklist

Use this checklist before onboarding a customer repo.

- [ ] Running command from repo root works with the host project workflow entrypoint.
- [ ] `worai.toml` contains expected profiles and resolves all `${ENV_VAR}` placeholders
- [ ] Profile has a valid input source (`urls` or `sheets_url` + `sheets_name`)
- [ ] `sheets_service_account` is valid JSON or a valid readable path
- [ ] `profiles/<name>/mappings` exists and contains the default/target mapping
- [ ] `profiles/<name>/templates` exists (or profile intentionally has none)
- [ ] `profiles/_base/postprocessors.toml` exists (or intentionally absent)
- [ ] `profiles/<name>/postprocessors.toml` exists (or intentionally absent)
- [ ] Every postprocessor class import resolves in the configured interpreter (`python` field/default)
- [ ] `--debug` run writes output under `output/debug_cloud/<profile>/`
  (`<sha256(url)>.ttl`, `<sha256(url)>.html`, `<sha256(url)>.xhtml`)
- [ ] At least one smoke test profile run completes without callback/postprocessor exceptions

## Suggested Onboarding Workflow

1. Copy this contract file into the customer repo (or keep a centrally versioned copy).
2. Create/verify profile directories and `worai.toml`.
3. Configure profile/base `postprocessors.toml` with class entries and interpreter defaults.
4. Run one profile in debug mode.
5. Validate debug output and patching behavior.
6. Add project-specific CI smoke command for one representative profile.

## Standard Smoke Command (Runner Contract)

```bash
python -m wordlift_sdk.kg_build.postprocessor_runner \
  --class my_project.postprocessors.sample:SamplePostprocessor \
  --input-graph /abs/path/to/input_graph.nq \
  --output-graph /abs/path/to/output_graph.nq \
  --context /abs/path/to/context.json
```
