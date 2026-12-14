from __future__ import annotations

from pathlib import Path

import pytest
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import SH

from wordlift_sdk.validation import shacl


def _validation_result() -> shacl.ValidationResult:
    report_graph = Graph()
    violation = URIRef("urn:result:violation")
    warning = URIRef("urn:result:warning")
    violation_shape = URIRef("urn:shape:headline")
    warning_shape = URIRef("urn:shape:image")
    focus = URIRef("https://example.com/article#post")
    report_graph.add((violation, SH.resultSeverity, SH.Violation))
    report_graph.add((violation, SH.sourceShape, violation_shape))
    report_graph.add((violation, SH.focusNode, focus))
    report_graph.add((violation, SH.resultPath, URIRef("http://schema.org/headline")))
    report_graph.add((violation, SH.resultMessage, Literal("Missing headline")))
    report_graph.add((warning, SH.resultSeverity, SH.Warning))
    report_graph.add((warning, SH.sourceShape, warning_shape))
    report_graph.add((warning, SH.focusNode, focus))
    report_graph.add((warning, SH.resultPath, URIRef("http://schema.org/image")))
    report_graph.add((warning, SH.resultMessage, Literal("Image type is broad")))
    return shacl.ValidationResult(
        conforms=False,
        report_text="report",
        report_graph=report_graph,
        data_graph=Graph(),
        shape_source_map={
            violation_shape: "google-article",
            warning_shape: "schemaorg-grammar",
        },
        warning_count=1,
    )


def test_resolve_shape_specs_include_exclude_and_extra(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        shacl, "_shape_resource_names", lambda: ["google-article.ttl", "schemaorg.ttl"]
    )
    custom = tmp_path / "custom.ttl"
    custom.write_text("", encoding="utf-8")
    specs = shacl.resolve_shape_specs(
        builtin_shapes=["google-article"],
        exclude_builtin_shapes=["google-article"],
        extra_shapes=[custom.as_posix()],
    )
    assert specs == [custom.as_posix()]


def test_resolve_shape_specs_unknown_builtin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shacl, "_shape_resource_names", lambda: ["google-article.ttl"])
    with pytest.raises(RuntimeError, match="Unknown builtin shape value"):
        shacl.resolve_shape_specs(builtin_shapes=["missing"])


def test_resolve_shape_specs_default_excludes_opt_in_shapes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        shacl,
        "_shape_resource_names",
        lambda: ["google-article.ttl", "google-image-license-metadata.ttl"],
    )
    specs = shacl.resolve_shape_specs()
    assert specs == ["google-article.ttl"]


def test_resolve_shape_specs_can_explicitly_include_opt_in_shapes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        shacl,
        "_shape_resource_names",
        lambda: ["google-article.ttl", "google-image-license-metadata.ttl"],
    )
    specs = shacl.resolve_shape_specs(builtin_shapes=["google-image-license-metadata"])
    assert specs == ["google-image-license-metadata.ttl"]


def test_resolve_shape_sources_default_excludes_opt_in_shapes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        shacl,
        "_shape_resource_names",
        lambda: ["google-article.ttl", "google-image-license-metadata.ttl"],
    )
    assert shacl._resolve_shape_sources(None) == ["google-article.ttl"]


def test_extract_and_filter_issues() -> None:
    issues = shacl.extract_validation_issues(_validation_result())
    assert len(issues) == 2
    assert {issue.level for issue in issues} == {"error", "warning"}
    error_issues = shacl.filter_validation_issues(issues, "error")
    assert len(error_issues) == 1
    assert error_issues[0].rule_id == "urn:shape:headline"
    assert error_issues[0].rule_set == "google-article"


def test_prepare_shapes_caches_shape_loading(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"count": 0}

    def fake_load(shape_specs):
        calls["count"] += 1
        return Graph(), {}

    monkeypatch.setattr(shacl, "_load_shapes_graph", fake_load)
    monkeypatch.setattr(
        shacl, "_resolve_shape_sources", lambda specs: ["google-article.ttl"]
    )
    shacl._prepare_shapes_cached.cache_clear()

    first = shacl.prepare_shapes(["google-article"])
    second = shacl.prepare_shapes(["google-article"])

    assert first is second
    assert calls["count"] == 1


def test_prepared_validator_reuses_warmed_validator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    init_calls = {"count": 0}
    run_calls = {"count": 0}

    class _FakeShaclGraph:
        def __init__(self):
            self.shapes = []

    class _FakeValidator:
        def __init__(self, data_graph, *, shacl_graph, options):
            init_calls["count"] += 1
            self.data_graph = data_graph
            self.shacl_graph = _FakeShaclGraph()
            self.options = dict(options)
            self.pre_inferenced = False
            self._target_graph = None

        @classmethod
        def _run_pre_inference(cls, target_graph, inference_option):
            pass

        def run(self):
            run_calls["count"] += 1
            return True, Graph(), "ok"

    monkeypatch.setattr("pyshacl.Validator", _FakeValidator)
    prepared = shacl.PreparedShapes(
        shape_specs=("google-article.ttl",),
        shapes_graph=Graph(),
        shape_source_map={},
    )
    validator = shacl.PreparedShaclValidator(prepared)

    first = validator.validate_graph(Graph(), normalize_schema_org=False)
    second = validator.validate_graph(Graph(), normalize_schema_org=False)

    assert init_calls["count"] == 1
    assert run_calls["count"] == 2
    assert first.conforms is True
    assert second.report_text == "ok"


def test_default_shapes_report_faqpage_issues_under_wordlift_rule_set(
    tmp_path: Path,
) -> None:
    data = tmp_path / "faq.jsonld"
    data.write_text(
        '{"@context": "https://schema.org", "@type": "FAQPage",'
        ' "mainEntity": {"@type": "Question", "name": "Q?"}}',
        encoding="utf-8",
    )
    result = shacl.validate_file(data.as_posix())
    rule_sets = {
        issue.rule_set
        for issue in shacl.extract_validation_issues(result)
        if issue.level == "error"
    }
    assert "wordlift-faqpage" in rule_sets
