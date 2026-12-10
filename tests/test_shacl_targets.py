from rdflib import Graph, URIRef
from rdflib.namespace import RDF, RDFS, SH

from wordlift_sdk.validation.shacl_targets import ShapeTargetIndex

EX = "https://example.com/"


class _Shape:
    def __init__(
        self,
        node,
        *,
        nodes=(),
        classes=(),
        implicit=(),
        objects_of=(),
        subjects_of=(),
        custom=False,
    ):
        self.node = URIRef(node) if isinstance(node, str) else node
        self.sg = Graph()
        if custom:
            self.sg.add((self.node, SH.target, URIRef(EX + "t")))
        # pyshacl hands these back as lazy iterables
        self._targets = (
            iter(nodes),
            iter(classes),
            iter(implicit),
            iter(objects_of),
            iter(subjects_of),
        )

    def target(self):
        return self._targets


def _graph(*triples):
    g = Graph()
    for t in triples:
        g.add(tuple(URIRef(x) if isinstance(x, str) else x for x in t))
    return g


def test_selects_shapes_by_type_ancestor_and_predicate():
    shapes = [
        _Shape(EX + "ByClass", classes=[URIRef(EX + "Thing")]),
        _Shape(EX + "ByImplicit", implicit=[URIRef(EX + "Other")]),
        _Shape(EX + "BySubject", subjects_of=[URIRef(EX + "name")]),
        _Shape(EX + "ByObject", objects_of=[URIRef(EX + "author")]),
        _Shape(EX + "NoTargets"),
    ]
    graph = _graph(
        (EX + "a", RDF.type, EX + "Book"),
        (EX + "Book", RDFS.subClassOf, EX + "Thing"),
        (EX + "a", EX + "name", EX + "n"),
    )

    assert ShapeTargetIndex(shapes).select(graph) == [EX + "ByClass", EX + "BySubject"]


def test_unmatched_graph_falls_back_to_all_shapes():
    index = ShapeTargetIndex([_Shape(EX + "S", classes=[URIRef(EX + "Thing")])])

    assert index.select(_graph((EX + "a", EX + "p", EX + "b"))) is None


def test_target_nodes_custom_targets_and_non_url_shapes_force_full_runs():
    from rdflib import BNode

    graph = _graph((EX + "a", RDF.type, EX + "Thing"))
    for shape in (
        _Shape(EX + "S", nodes=[URIRef(EX + "a")]),
        _Shape(EX + "S", custom=True),
        _Shape(BNode(), classes=[URIRef(EX + "Thing")]),
        _Shape("tag:example,2026:s", classes=[URIRef(EX + "Thing")]),
    ):
        assert ShapeTargetIndex([shape]).select(graph) is None


def test_prefiltered_validation_reports_what_a_full_run_reports():
    from pathlib import Path

    from wordlift_sdk.validation.shacl import (
        PreparedShaclValidator,
        _normalize_schema_org_uris,
    )

    fixture = Path(__file__).parent / "fixtures/search_gallery/book/jsonld"
    graph = Graph().parse(min(fixture.glob("*.jsonld")), format="json-ld")
    validator = PreparedShaclValidator.from_shape_specs(None)

    prefiltered = validator.validate_graph(graph)
    inferred = validator._validator._target_graph
    selected = validator._target_index.select(inferred)
    assert selected is not None
    assert len(selected) < len(validator._target_index._indexed)
    full = validator._validator
    full.data_graph = _normalize_schema_org_uris(graph)
    full.pre_inferenced = False
    full._target_graph = None
    full.options["use_shapes"] = None
    conforms, report, _ = full.run()

    def results(g):
        keys = (SH.focusNode, SH.resultPath, SH.sourceShape, SH.resultSeverity)
        return {
            tuple(g.value(r, k) for k in keys)
            for r in g.subjects(SH.resultSeverity, None)
            if "DomainRule" not in str(g.value(r, SH.sourceShape))
        }

    assert prefiltered.conforms == conforms
    assert results(prefiltered.report_graph) == results(report)


def test_concurrent_calls_do_not_share_per_call_state(monkeypatch):
    import threading
    import time

    from wordlift_sdk.validation import shacl

    class _FakeShaclGraph:
        shapes = ()

    class _FakeValidator:
        def __init__(self, data_graph, *, shacl_graph, options):
            self.shacl_graph = _FakeShaclGraph()
            self.options = dict(options)

        @classmethod
        def _run_pre_inference(cls, target_graph, inference_option):
            pass

        def run(self):
            seen = self.data_graph
            time.sleep(0.01)  # let another thread overwrite shared state
            mixed = self.data_graph is not seen or len(self._target_graph) != len(seen)
            return not mixed, Graph(), ""

    monkeypatch.setattr("pyshacl.Validator", _FakeValidator)
    validator = shacl.PreparedShaclValidator(
        shacl.PreparedShapes(shape_specs=(), shapes_graph=Graph(), shape_source_map={})
    )
    graphs = [
        _graph(*((EX + f"s{i}", EX + "p", EX + f"o{j}") for j in range(i + 1)))
        for i in range(8)
    ]
    results = []
    threads = [
        threading.Thread(
            target=lambda g=g: results.append(
                validator.validate_graph(g, normalize_schema_org=False).conforms
            )
        )
        for g in graphs
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results == [True] * len(graphs)


def test_advanced_mode_runs_every_shape(monkeypatch):
    from wordlift_sdk.validation import shacl

    seen = {}

    class _FakeShaclGraph:
        shapes = ()

    class _FakeValidator:
        def __init__(self, data_graph, *, shacl_graph, options):
            self.shacl_graph = _FakeShaclGraph()
            self.options = dict(options)

        @classmethod
        def _run_pre_inference(cls, target_graph, inference_option):
            pass

        def run(self):
            seen["use_shapes"] = self.options["use_shapes"]
            return True, Graph(), ""

    monkeypatch.setattr("pyshacl.Validator", _FakeValidator)
    validator = shacl.PreparedShaclValidator(
        shacl.PreparedShapes(shape_specs=(), shapes_graph=Graph(), shape_source_map={})
    )
    validator._target_index.select = lambda graph: [EX + "Picked"]
    graph = _graph((EX + "a", RDF.type, EX + "Thing"))

    validator.validate_graph(graph, normalize_schema_org=False)
    assert seen["use_shapes"] == [EX + "Picked"]

    validator._validator.options["advanced"] = True
    validator.validate_graph(graph, normalize_schema_org=False)
    assert seen["use_shapes"] is None
