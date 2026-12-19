from collections.abc import Mapping
from pathlib import Path

from .classifier import (
    FACETS, Classification, ClassificationError, Taxonomy, read_label_json, validate_labels,
)
from .models import REPO_NAME


def load_overrides(path: Path, taxonomy: Taxonomy) -> dict[str, dict[str, list[str]]]:
    value = read_label_json(path)
    if not isinstance(value, dict):
        raise ClassificationError("Overrides must be keyed by owner/repository")
    overrides = {}
    for name, override in value.items():
        key = name.lower()
        if not REPO_NAME.fullmatch(name) or key in overrides:
            raise ClassificationError("Invalid or duplicate repository name in overrides")
        if not isinstance(override, dict) or set(override) - set(FACETS):
            raise ClassificationError(f"Invalid override facets for {name}")
        overrides[key] = {
            facet: validate_labels(labels, facet, getattr(taxonomy, facet), allow_empty=True)
            for facet, labels in override.items()
        }
    return overrides


def apply_overrides(generated: Classification, override: Mapping[str, list[str]]) -> Classification:
    return Classification(
        override.get("types", generated.types),
        override.get("subjects", generated.subjects),
    )
