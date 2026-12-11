"""Pick the SHACL shapes that can have focus nodes in a data graph.

pyshacl runs every shape of the shapes graph on every data graph and works out each
shape's focus nodes on the spot. With the built-in schema.org and Google shapes that
is ~23k shapes for a page graph of a dozen nodes, and almost all of them target
classes or predicates the page doesn't use. A shape's targets are fixed, so they are
indexed once; per data graph only the shapes whose targets occur in it are run.
Other shapes are still reached through ``sh:node``/``sh:property`` of the shapes that
run, exactly as before.
"""

from __future__ import annotations

from dataclasses import dataclass

from rdflib import Graph, URIRef
from rdflib.namespace import RDF, RDFS, SH

# Shape IRIs that pyshacl's ``use_shapes`` option passes through unchanged; anything
# else is treated as a CURIE there, so a graph needing such a shape runs in full.
_USE_SHAPES_SCHEMES = ("http:", "https:", "urn:", "file:")


@dataclass(frozen=True)
class _ShapeTargets:
    node: URIRef
    classes: frozenset
    subjects_of: frozenset
    objects_of: frozenset


class ShapeTargetIndex:
    """Index of the shapes that declare targets, in shapes-graph order."""

    def __init__(self, shapes) -> None:
        self._indexed: list[_ShapeTargets] = []
        # A shape the index can't select exactly (sh:targetNode, SHACL-AF sh:target,
        # a blank-node or non-URL IRI): when one has targets, run every shape.
        self._always_full = False
        for shape in shapes:
            # pyshacl returns lazy iterables here; materialise before testing them.
            nodes, classes, implicit, objects_of, subjects_of = (
                frozenset(targets) for targets in shape.target()
            )
            custom = next(shape.sg.objects(shape.node, SH.target), None)
            if not (
                nodes or classes or implicit or objects_of or subjects_of or custom
            ):
                continue  # no targets: only reachable from another shape
            if nodes or custom or not _usable_iri(shape.node):
                self._always_full = True
                continue
            self._indexed.append(
                _ShapeTargets(
                    node=shape.node,
                    classes=classes | implicit,
                    subjects_of=subjects_of,
                    objects_of=objects_of,
                )
            )

    def select(self, inferred_graph: Graph) -> list[str] | None:
        """Shape IRIs with focus nodes in *inferred_graph*, or ``None`` for all.

        *inferred_graph* must be the graph pyshacl validates (after RDFS inference):
        class targets match its ``rdf:type`` values and their ``rdfs:subClassOf``
        ancestors in that graph, as in pyshacl's ``Shape.focus_nodes``.
        """
        if self._always_full:
            return None
        types = set(inferred_graph.objects(None, RDF.type))
        classes = set(types)
        for cls in types:
            classes.update(inferred_graph.transitive_objects(cls, RDFS.subClassOf))
        predicates = set(inferred_graph.predicates())
        selected = [
            str(t.node)
            for t in self._indexed
            if t.classes & classes
            or t.subjects_of & predicates
            or t.objects_of & predicates
        ]
        # pyshacl reads an empty use_shapes as "all shapes".
        return selected or None


def _usable_iri(node) -> bool:
    return isinstance(node, URIRef) and str(node).lower().startswith(
        _USE_SHAPES_SCHEMES
    )
