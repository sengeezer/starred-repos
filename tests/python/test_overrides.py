import pytest

from starred_catalog.classifier import Classification, ClassificationError, Taxonomy
from starred_catalog.overrides import apply_overrides, load_overrides


def test_override_only_replaces_supplied_facet():
    generated = Classification(["tool"], ["AI"])
    assert apply_overrides(generated, {"types": ["skill"]}) == Classification(["skill"], ["AI"])
    assert apply_overrides(generated, {"subjects": []}) == Classification(["tool"], [])
    assert apply_overrides(generated, {}) == generated


@pytest.mark.parametrize("contents", [
    '{"a/tool":{"subjects":["unknown"]}}',
    '{"a/tool":{"type":["tool"]}}',
    '{"A/Tool":{"types":["tool"]},"a/tool":{"types":["skill"]}}',
])
def test_invalid_overrides_fail_before_sync(tmp_path, contents):
    path = tmp_path / "overrides.json"
    path.write_text(contents)
    with pytest.raises(ClassificationError):
        load_overrides(path, Taxonomy(("tool", "skill"), ("AI", "web")))


def test_valid_overrides_use_case_insensitive_repository_keys(tmp_path):
    path = tmp_path / "overrides.json"
    path.write_text('{"A/Tool":{"subjects":[]}}')
    assert load_overrides(path, Taxonomy(("tool",), ("AI",))) == {"a/tool": {"subjects": []}}
