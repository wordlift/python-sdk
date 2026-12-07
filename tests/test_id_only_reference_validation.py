"""@id-only references are not validated, as in Google's Rich Results Test.

An entity the page only references by ``{"@id": ...}`` and never describes is
left out of the report.
"""

import json

import pytest
from rdflib import Graph

from wordlift_sdk.validation.shacl import (
    PreparedShaclValidator,
    ValidationResult,
    assign_stable_jsonld_ids,
    extract_validation_issues,
)

_COLLEGE = "https://example.com/college"
_OFFICE = "https://example.com/office"
_ALUMNI_RANGE = "Schema.org range check: alumniOf."


@pytest.fixture(scope="module")
def validator() -> PreparedShaclValidator:
    return PreparedShaclValidator.from_shape_specs()


def _validate(validator: PreparedShaclValidator, *nodes: dict):
    """Validate the way the monitor does: stable ids, parse, validate, extract."""
    doc = {"@context": "https://schema.org", "@graph": list(nodes)}
    graph = Graph()
    graph.parse(data=json.dumps(assign_stable_jsonld_ids(doc)), format="json-ld")
    result = validator.validate_graph(graph)
    issues = extract_validation_issues(
        ValidationResult(
            conforms=result.conforms,
            report_text=result.report_text,
            report_graph=result.report_graph,
            data_graph=result.data_graph,
            shape_source_map=validator.prepared_shapes.shape_source_map,
            warning_count=result.warning_count,
        ),
        doc,
    )
    return result, issues


def _person(alumni_of: dict) -> dict:
    return {
        "@type": "Person",
        "@id": "https://example.com/me",
        "name": "Me",
        "alumniOf": alumni_of,
    }


def _job(job_location: dict) -> dict:
    return {
        "@type": "JobPosting",
        "@id": "https://example.com/job",
        "title": "Engineer",
        "description": "Build things.",
        "datePosted": "2026-01-01",
        "hiringOrganization": {"@type": "Organization", "name": "Acme"},
        "jobLocation": job_location,
    }


def test_id_only_reference_is_skipped(validator) -> None:
    result, issues = _validate(validator, _person({"@id": _COLLEGE}))

    assert _ALUMNI_RANGE not in [issue.message for issue in issues]
    assert _ALUMNI_RANGE not in result.report_text
    assert result.warning_count == sum(i.severity == "Warning" for i in issues)


def test_reference_described_elsewhere_is_still_validated(validator) -> None:
    _, issues = _validate(
        validator,
        _person({"@id": _COLLEGE}),
        {"@type": "Place", "@id": _COLLEGE, "name": "Not an organization"},
    )

    assert _ALUMNI_RANGE in [issue.message for issue in issues]


def test_schema_org_enum_value_is_still_validated(validator) -> None:
    product = {
        "@type": "Product",
        "@id": "https://example.com/p",
        "name": "P",
        "image": "https://example.com/p.jpg",
        "offers": {
            "@type": "Offer",
            "price": "10",
            "priceCurrency": "EUR",
            "availability": {"@id": "https://schema.org/InStok"},
        },
    }

    result, _ = _validate(validator, product)

    assert "InStok" in result.report_text


def test_inline_object_without_data_is_still_validated(validator) -> None:
    # All properties null: the inline object has no triples, like a reference,
    # but it is not one, so its missing address is still a violation.
    result, _ = _validate(validator, _job({"address": None}))

    assert result.conforms is False


def test_conforms_when_only_violation_is_on_id_only_reference(validator) -> None:
    reference, _ = _validate(validator, _job({"@id": _OFFICE}))
    # Control: the same location described without an address is a violation.
    described, _ = _validate(
        validator,
        _job({"@id": _OFFICE}),
        {"@type": "Place", "@id": _OFFICE, "name": "Office"},
    )

    assert described.conforms is False
    assert reference.conforms is True
    assert "Conforms: True" in reference.report_text
