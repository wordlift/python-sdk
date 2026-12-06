from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from rdflib import Literal, URIRef

from wordlift_sdk.kg_build.config.loader import ProfileConfigError, load_profile_config
from wordlift_sdk.kg_build.protocol import ProfileImportProtocol


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def _context() -> SimpleNamespace:
    return SimpleNamespace(
        account=SimpleNamespace(dataset_uri="https://data.example.com/dataset"),
        client_configuration=SimpleNamespace(api_key={}),
        configuration_provider=SimpleNamespace(
            get_value=lambda *_args, **_kwargs: None
        ),
    )


def test_runtime_inherits_from_base_when_selected_missing(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles._base]
        postprocessor_runtime = "persistent"

        [profiles.alpha]
        """,
    )

    config = load_profile_config(tmp_path / "worai.toml")
    profile = config.get("alpha")
    protocol = ProfileImportProtocol(
        context=_context(),
        profile=profile,
        root_dir=tmp_path,
    )

    assert profile.settings["postprocessor_runtime"] == "persistent"
    # Verify the protocol accepted the inherited runtime (service is initialised without error)
    assert protocol._postprocessor_service is not None


def test_validation_settings_parse_into_profile_settings(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.alpha]
        mapping = "default.yarrrml"
        shacl_validate_mode = "fail"
        shacl_builtin_shapes = "google-article, schemaorg-grammar"
        shacl_exclude_builtin_shapes = "schemaorg-grammar"
        shacl_extra_shapes = "https://example.com/custom.ttl"
        import_hash_mode = "write"
        materialization_backend = "worph"
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    assert profile.settings["shacl_validate_mode"] == "fail"
    assert profile.settings["shacl_builtin_shapes"] == [
        "google-article",
        "schemaorg-grammar",
    ]
    assert profile.settings["shacl_exclude_builtin_shapes"] == ["schemaorg-grammar"]
    assert profile.settings["shacl_extra_shapes"] == ["https://example.com/custom.ttl"]
    assert profile.settings["import_hash_mode"] == "write"
    assert profile.settings["materialization_backend"] == "worph"


def test_custom_profile_settings_are_preserved_in_runtime_settings(
    tmp_path: Path,
) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.alpha]
        mapping = "default.yarrrml"
        disable_article_markup = true
        custom_nested = { enabled = true, label = "article-kill-switch" }
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")

    assert profile.settings["disable_article_markup"] is True
    assert profile.settings["custom_nested"] == {
        "enabled": True,
        "label": "article-kill-switch",
    }
    assert "mapping" not in profile.settings


def test_profile_with_only_api_key_uses_default_mapping_and_routes(
    tmp_path: Path,
) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.en]
        api_key = "test-key"
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("en")
    assert profile.mapping == "default.yarrrml"
    assert [(route.pattern, route.mapping) for route in profile.routes] == [
        (".*", "default.yarrrml")
    ]


def test_base_mapping_is_inherited_when_selected_profile_omits_mapping(
    tmp_path: Path,
) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles._base]
        mapping = "base.yarrrml"

        [profiles.alpha]
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    assert profile.mapping == "base.yarrrml"
    assert [(route.pattern, route.mapping) for route in profile.routes] == [
        (".*", "base.yarrrml")
    ]


def test_explicit_mappings_without_catch_all_append_fallback_mapping(
    tmp_path: Path,
) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.alpha]
        mapping = "fallback.yarrrml"
        mappings = [
          { pattern = "^https://example.com/news/", mapping = "news.yarrrml" },
          { pattern = "^https://example.com/blog/", mapping = "blog.yarrrml" }
        ]
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    assert [(route.pattern, route.mapping) for route in profile.routes] == [
        ("^https://example.com/news/", "news.yarrrml"),
        ("^https://example.com/blog/", "blog.yarrrml"),
        (".*", "fallback.yarrrml"),
    ]


def test_explicit_mappings_with_catch_all_preserve_existing_behavior(
    tmp_path: Path,
) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.alpha]
        mapping = "fallback.yarrrml"
        mappings = [
          { pattern = "^https://example.com/news/", mapping = "news.yarrrml" },
          { pattern = ".*", mapping = "all.yarrrml" }
        ]
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    assert [(route.pattern, route.mapping) for route in profile.routes] == [
        ("^https://example.com/news/", "news.yarrrml"),
        (".*", "all.yarrrml"),
    ]


def test_invalid_mapping_mode_raises_profile_config_error(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.alpha]
        mapping_mode = "jsonpath"
        """,
    )

    with pytest.raises(ProfileConfigError, match="only mapping_mode='xpath'"):
        load_profile_config(tmp_path / "worai.toml")


def test_mappings_must_be_array_of_tables(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.alpha]
        mappings = "invalid"
        """,
    )

    with pytest.raises(
        ProfileConfigError, match="'mappings' must be an array of tables"
    ):
        load_profile_config(tmp_path / "worai.toml")


def test_mapping_routes_require_table_items(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.alpha]
        mappings = ["invalid"]
        """,
    )

    with pytest.raises(ProfileConfigError, match="each mapping route must be a table"):
        load_profile_config(tmp_path / "worai.toml")


def test_mapping_routes_require_pattern_and_mapping(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.alpha]
        mappings = [{ pattern = "^https://example.com/" }]
        """,
    )

    with pytest.raises(
        ProfileConfigError, match="each mapping route requires 'pattern' and 'mapping'"
    ):
        load_profile_config(tmp_path / "worai.toml")


def test_unknown_profile_lookup_raises_profile_config_error(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.alpha]
        """,
    )

    config = load_profile_config(tmp_path / "worai.toml")
    with pytest.raises(ProfileConfigError, match="Unknown profile: missing"):
        config.get("missing")


def test_missing_config_file_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Config not found"):
        load_profile_config(tmp_path / "missing.toml")


def test_missing_profiles_section_raises_profile_config_error(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [not_profiles]
        value = "x"
        """,
    )

    with pytest.raises(
        ProfileConfigError, match="must define a non-empty \\[profiles\\] section"
    ):
        load_profile_config(tmp_path / "worai.toml")


def test_strict_env_interpolation_missing_value_raises(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.alpha]
        api_key = "${WORDLIFT_API_KEY_EN}"
        """,
    )

    with pytest.raises(
        ProfileConfigError,
        match="Missing environment variable 'WORDLIFT_API_KEY_EN' for profile 'alpha'",
    ):
        load_profile_config(tmp_path / "worai.toml", env={})


def test_template_override_prefers_selected_relative_path(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles._base]

        [profiles.alpha]
        """,
    )
    _write(
        tmp_path / "profiles" / "_base" / "templates" / "entity.ttl",
        """
        @prefix ex: <https://example.com/> .
        ex:s ex:p "base" .
        """,
    )
    _write(
        tmp_path / "profiles" / "alpha" / "templates" / "entity.ttl",
        """
        @prefix ex: <https://example.com/> .
        ex:s ex:p "selected" .
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    protocol = ProfileImportProtocol(
        context=_context(),
        profile=profile,
        root_dir=tmp_path,
    )
    protocol._ensure_templates_loaded()

    assert protocol._template_graph is not None
    assert (
        URIRef("https://example.com/s"),
        URIRef("https://example.com/p"),
        Literal("selected"),
    ) in protocol._template_graph
    assert (
        URIRef("https://example.com/s"),
        URIRef("https://example.com/p"),
        Literal("base"),
    ) not in protocol._template_graph


def test_exports_override_prefers_selected_key(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles._base]

        [profiles.alpha]
        """,
    )
    _write(
        tmp_path / "profiles" / "_base" / "templates" / "exports.toml",
        """
        shared = "base"
        base_only = "b"
        """,
    )
    _write(
        tmp_path / "profiles" / "alpha" / "templates" / "exports.toml",
        """
        shared = "selected"
        selected_only = "s"
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    protocol = ProfileImportProtocol(
        context=_context(),
        profile=profile,
        root_dir=tmp_path,
    )
    protocol._ensure_templates_loaded()

    assert protocol._template_exports == {
        "shared": "selected",
        "base_only": "b",
        "selected_only": "s",
    }


def test_mappings_inheritance_and_selected_path_override(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles._base]
        mapping = "default.yarrrml"

        [profiles.alpha]
        """,
    )
    _write(
        tmp_path / "profiles" / "_base" / "mappings" / "default.yarrrml", "mappings: {}"
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    protocol = ProfileImportProtocol(
        context=_context(),
        profile=profile,
        root_dir=tmp_path,
    )
    inherited_path = protocol._resolve_mapping_path("https://example.com/page")
    assert (
        inherited_path
        == tmp_path / "profiles" / "_base" / "mappings" / "default.yarrrml"
    )

    _write(
        tmp_path / "profiles" / "alpha" / "mappings" / "default.yarrrml",
        "mappings: { selected: {} }",
    )
    overridden_path = protocol._resolve_mapping_path("https://example.com/page")
    assert (
        overridden_path
        == tmp_path / "profiles" / "alpha" / "mappings" / "default.yarrrml"
    )


def test_profile_specific_only_projects_keep_existing_behavior(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.alpha]
        mapping = "custom.yarrrml"
        """,
    )
    _write(
        tmp_path / "profiles" / "alpha" / "mappings" / "custom.yarrrml",
        "mappings: { profile: {} }",
    )
    _write(
        tmp_path / "profiles" / "alpha" / "templates" / "exports.toml",
        """
        only = "alpha"
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    protocol = ProfileImportProtocol(
        context=_context(),
        profile=profile,
        root_dir=tmp_path,
    )
    resolved = protocol._resolve_mapping_path("https://example.com/page")
    protocol._ensure_templates_loaded()

    assert profile.mapping == "custom.yarrrml"
    assert resolved == tmp_path / "profiles" / "alpha" / "mappings" / "custom.yarrrml"
    assert protocol._template_exports == {"only": "alpha"}


def test_base_root_exports_available_to_selected_templates(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles._base]

        [profiles.alpha]
        """,
    )
    _write(
        tmp_path / "profiles" / "_base" / "exports.toml.j2",
        """
        organization_iri = "{{ dataset_uri }}/organizations/base-org"
        """,
    )
    _write(
        tmp_path / "profiles" / "alpha" / "templates" / "entity.ttl.j2",
        """
        @prefix ex: <https://example.com/> .
        ex:s ex:p <{{ exports.organization_iri }}> .
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    protocol = ProfileImportProtocol(
        context=_context(),
        profile=profile,
        root_dir=tmp_path,
    )
    protocol._ensure_templates_loaded()

    assert protocol._template_exports is not None
    assert protocol._template_exports["organization_iri"].endswith(
        "/organizations/base-org"
    )
    assert protocol._template_graph is not None
    assert (
        URIRef("https://example.com/s"),
        URIRef("https://example.com/p"),
        URIRef("https://data.example.com/dataset/organizations/base-org"),
    ) in protocol._template_graph


def test_base_templates_with_empty_selected_exports_still_use_base(
    tmp_path: Path,
) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles._base]

        [profiles.alpha]
        """,
    )
    _write(
        tmp_path / "profiles" / "_base" / "exports.toml",
        """
        organization_iri = "https://example.com/base-org"
        """,
    )
    _write(
        tmp_path / "profiles" / "_base" / "templates" / "entity.ttl.j2",
        """
        @prefix ex: <https://example.com/> .
        ex:s ex:p <{{ exports.organization_iri }}> .
        """,
    )
    _write(
        tmp_path / "profiles" / "alpha" / "exports.toml",
        """
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    protocol = ProfileImportProtocol(
        context=_context(),
        profile=profile,
        root_dir=tmp_path,
    )
    protocol._ensure_templates_loaded()

    assert protocol._template_exports == {
        "organization_iri": "https://example.com/base-org"
    }
    assert protocol._template_graph is not None
    assert (
        URIRef("https://example.com/s"),
        URIRef("https://example.com/p"),
        URIRef("https://example.com/base-org"),
    ) in protocol._template_graph


def test_selected_root_exports_override_base_key(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles._base]

        [profiles.alpha]
        """,
    )
    _write(
        tmp_path / "profiles" / "_base" / "exports.toml",
        """
        organization_iri = "https://example.com/base-org"
        """,
    )
    _write(
        tmp_path / "profiles" / "alpha" / "exports.toml",
        """
        organization_iri = "https://example.com/selected-org"
        """,
    )
    _write(
        tmp_path / "profiles" / "_base" / "templates" / "entity.ttl.j2",
        """
        @prefix ex: <https://example.com/> .
        ex:s ex:p <{{ exports.organization_iri }}> .
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    protocol = ProfileImportProtocol(
        context=_context(),
        profile=profile,
        root_dir=tmp_path,
    )
    protocol._ensure_templates_loaded()

    assert protocol._template_exports is not None
    assert (
        protocol._template_exports["organization_iri"]
        == "https://example.com/selected-org"
    )
    assert protocol._template_graph is not None
    assert (
        URIRef("https://example.com/s"),
        URIRef("https://example.com/p"),
        URIRef("https://example.com/selected-org"),
    ) in protocol._template_graph


def test_missing_export_key_reports_lookup_diagnostics(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles._base]

        [profiles.alpha]
        """,
    )
    _write(
        tmp_path / "profiles" / "_base" / "templates" / "entity.ttl.j2",
        """
        @prefix ex: <https://example.com/> .
        ex:s ex:p <{{ exports.organization_iri }}> .
        """,
    )

    profile = load_profile_config(tmp_path / "worai.toml").get("alpha")
    protocol = ProfileImportProtocol(
        context=_context(),
        profile=profile,
        root_dir=tmp_path,
    )

    with pytest.raises(RuntimeError) as exc_info:
        protocol._ensure_templates_loaded()

    message = str(exc_info.value)
    assert "profile 'alpha'" in message
    assert "Searched exports files:" in message
    assert "profiles/_base/exports.toml" in message
    assert "Loaded exports files: []" in message
    assert "_base exports loaded: False" in message


_MULTI_PROFILE = """
[profiles._base]
api_key = "${BASE_KEY}"
concurrency = "${BASE_CONCURRENCY}"

[profiles.de]
api_key = "${KEY_DE}"
concurrency = 4

[profiles.fr]
api_key = "${KEY_FR}"
sitemap_url = "${SITEMAP_URL}"
concurrency = "${FR_CONCURRENCY}"

[profiles.fr.extra]
nested = ["a", { deep = "${FR_NESTED}" }]

[profiles.it]
inherit = "fr"
"""

_MULTI_PROFILE_ENV = (
    "BASE_KEY",
    "BASE_CONCURRENCY",
    "KEY_DE",
    "KEY_FR",
    "SITEMAP_URL",
    "FR_CONCURRENCY",
    "FR_NESTED",
)


@pytest.fixture
def clean_multi_profile_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in _MULTI_PROFILE_ENV:
        monkeypatch.delenv(name, raising=False)


def test_selected_profile_ignores_unset_env_of_other_profiles(
    tmp_path: Path, clean_multi_profile_env: None
) -> None:
    _write(tmp_path / "worai.toml", _MULTI_PROFILE)

    config = load_profile_config(
        tmp_path / "worai.toml", env={"KEY_DE": "wl_de"}, profile="de"
    )

    profile = config.get("de")
    assert profile.api_key == "wl_de"
    assert profile.settings["concurrency"] == 4
    assert "sitemap_url" not in profile.settings
    with pytest.raises(ProfileConfigError, match="Unknown profile: fr"):
        config.get("fr")


def test_selected_profile_still_fails_on_its_own_missing_env(
    tmp_path: Path, clean_multi_profile_env: None
) -> None:
    _write(tmp_path / "worai.toml", _MULTI_PROFILE)

    with pytest.raises(
        ProfileConfigError,
        match="Missing environment variable 'FR_NESTED' for profile 'fr'",
    ):
        load_profile_config(
            tmp_path / "worai.toml",
            env={
                "KEY_FR": "wl_fr",
                "SITEMAP_URL": "https://example.com/s.xml",
                "FR_CONCURRENCY": "2",
            },
            profile="fr",
        )


def test_selected_profile_resolves_inherited_nested_env(
    tmp_path: Path, clean_multi_profile_env: None
) -> None:
    _write(tmp_path / "worai.toml", _MULTI_PROFILE)

    config = load_profile_config(
        tmp_path / "worai.toml",
        env={
            "KEY_FR": "wl_fr",
            "SITEMAP_URL": "https://example.com/s.xml",
            "FR_CONCURRENCY": "2",
            "FR_NESTED": "deep",
        },
        profile="it",
    )

    profile = config.get("it")
    assert profile.api_key == "wl_fr"
    assert profile.settings["concurrency"] == 2
    assert profile.settings["extra"]["nested"][1]["deep"] == "deep"


def test_selected_profile_unknown_raises(tmp_path: Path) -> None:
    _write(tmp_path / "worai.toml", _MULTI_PROFILE)

    with pytest.raises(ProfileConfigError, match="Unknown profile: missing"):
        load_profile_config(tmp_path / "worai.toml", env={}, profile="missing")


def test_without_selected_profile_all_profiles_still_resolve(
    tmp_path: Path, clean_multi_profile_env: None
) -> None:
    _write(tmp_path / "worai.toml", _MULTI_PROFILE)

    with pytest.raises(ProfileConfigError, match="Missing environment variable"):
        load_profile_config(tmp_path / "worai.toml", env={"KEY_DE": "wl_de"})


def test_selected_profile_skips_invalid_sibling_profiles(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles.de]
        api_key = "wl_de"

        [profiles.loop_a]
        inherit = "loop_b"

        [profiles.loop_b]
        inherit = "loop_a"

        [profiles.bad_mode]
        mapping_mode = "css"
        """,
    )

    assert (
        load_profile_config(tmp_path / "worai.toml", env={}, profile="de")
        .get("de")
        .api_key
        == "wl_de"
    )
    with pytest.raises(ProfileConfigError, match="inheritance cycle"):
        load_profile_config(tmp_path / "worai.toml", env={})


def test_selected_profile_must_be_a_table(tmp_path: Path) -> None:
    _write(
        tmp_path / "worai.toml",
        """
        [profiles]
        de = "not a table"
        """,
    )

    with pytest.raises(ProfileConfigError, match="Profile 'de' must be a TOML table"):
        load_profile_config(tmp_path / "worai.toml", env={}, profile="de")
