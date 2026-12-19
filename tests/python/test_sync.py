import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from starred_catalog import sync
from starred_catalog.classifier import Classification, ClassificationError
from starred_catalog.github_api import GitHubAPIError
from starred_catalog.models import StarredRepo


def repo(name, description="A useful tool", **fields):
    return StarredRepo(
        f"owner/{name}", f"https://github.com/owner/{name}", description,
        fields.get("topics", ["tools", "ai"]), "Python", 12, "2026-01-01T00:00:00Z",
    )


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    state = tmp_path / "data" / "catalog.json"
    state.parent.mkdir()
    (state.parent / "taxonomy.json").write_text('{"types":["tool","skill"],"subjects":["AI","web"]}')
    (state.parent / "overrides.json").write_text('{"OWNER/A":{"types":["skill"],"subjects":[]}}')
    out = tmp_path / "site" / "catalog.json"
    monkeypatch.setattr(sync, "fetch_readme_excerpt", lambda name: pytest.fail("Unexpected README lookup"))
    return state, out


def test_sync_reuses_labels_while_refreshing_display_metadata(catalog, monkeypatch):
    state, out = catalog
    stars = [repo("a"), repo("b"), repo("removed"), repo("unchanged")]
    calls = []

    def classify(entry, taxonomy, *, readme):
        calls.append(entry.full_name)
        return Classification(["tool"], ["AI"])

    monkeypatch.setattr(sync, "fetch_public_stars", lambda username: stars)
    monkeypatch.setattr(sync, "classify", classify)
    first = sync.sync_catalog("example", state, out)
    assert (first.added, first.classified) == (4, 4)
    assert datetime.fromisoformat(first.updated_at).tzinfo == UTC
    first_data = json.loads(out.read_text())
    assert first_data["updated_at"] == first.updated_at
    a = next(entry for entry in first_data["repositories"] if entry["full_name"] == "owner/a")
    assert (a["types"], a["subjects"]) == (["skill"], [])

    calls.clear()
    stars[:] = [
        replace(stars[0], topics=["ai", "tools"], stargazers_count=99),
        replace(stars[1], description="Material change"), stars[3], repo("new"),
    ]
    second = sync.sync_catalog("example", state, out)
    assert (second.added, second.updated, second.removed, second.unchanged, second.classified) == (1, 2, 1, 1, 2)
    assert calls == ["owner/b", "owner/new"]
    active = {entry["full_name"]: entry for entry in json.loads(out.read_text())["repositories"]}
    assert set(active) == {"owner/a", "owner/b", "owner/new", "owner/unchanged"}
    assert active["owner/a"]["stargazers_count"] == 99
    assert active["owner/a"]["types"] == ["skill"]
    assert "fingerprint" not in active["owner/a"]

    calls.clear()
    previous_state = state.read_bytes()
    (state.parent / "overrides.json").write_text("{}")
    third = sync.sync_catalog("example", state, out)
    assert third.classified == 0 and not calls
    assert state.read_bytes() == previous_state
    assert third.updated_at >= second.updated_at
    active = {entry["full_name"]: entry for entry in json.loads(out.read_text())["repositories"]}
    assert (active["owner/a"]["types"], active["owner/a"]["subjects"]) == (["tool"], ["AI"])


@pytest.mark.parametrize("failure", ["github", "classifier", "unexpected-empty"])
def test_failed_refresh_leaves_both_prior_files_unchanged(catalog, monkeypatch, failure):
    state, out = catalog
    monkeypatch.setattr(sync, "fetch_public_stars", lambda username: [repo("a")])
    monkeypatch.setattr(sync, "classify", lambda *a, **kw: Classification(["tool"], ["AI"]))
    sync.sync_catalog("example", state, out)
    original = state.read_bytes(), out.read_bytes()

    def fetch(username):
        if failure == "github":
            raise GitHubAPIError("completing pagination failed")
        return [] if failure == "unexpected-empty" else [repo("b"), repo("c")]

    def classify(entry, *args, **kwargs):
        if entry.full_name == "owner/c":
            raise ClassificationError("invalid model output")
        return Classification(["tool"], ["AI"])

    monkeypatch.setattr(sync, "fetch_public_stars", fetch)
    monkeypatch.setattr(sync, "classify", classify)
    with pytest.raises((GitHubAPIError, ClassificationError)):
        sync.sync_catalog("example", state, out)
    assert out.read_bytes() == original[1]
    if failure == "classifier":
        cached = json.loads(state.read_text())["repositories"]
        assert cached["owner/a"] == json.loads(original[0])["repositories"]["owner/a"]
        assert "owner/c" not in cached
    else:
        assert state.read_bytes() == original[0]


def test_truncated_pagination_preserves_prior_files(catalog, monkeypatch):
    import io
    from starred_catalog import github_api

    state, out = catalog
    monkeypatch.setattr(sync, "fetch_public_stars", lambda username: [repo("a"), repo("b")])
    monkeypatch.setattr(sync, "classify", lambda *a, **kw: Classification(["tool"], ["AI"]))
    sync.sync_catalog("example", state, out)
    original = state.read_bytes(), out.read_bytes()

    page = io.BytesIO(json.dumps([{"starred_at": "2026-01-01T00:00:00Z", "repo": {
        "full_name": "owner/a", "html_url": "https://github.com/owner/a", "private": False,
        "visibility": "public", "topics": ["ai"], "description": "x", "language": None, "stargazers_count": 1,
    }}]).encode())
    page.status = 200
    page.headers = {"Link": '<https://api.github.com/user/1/starred?per_page=100&page=8>; rel="last"'}
    monkeypatch.setattr(sync, "fetch_public_stars", github_api.fetch_public_stars)
    monkeypatch.setattr(github_api, "urlopen", lambda *a, **kw: page)
    with pytest.raises(GitHubAPIError):
        sync.sync_catalog("example", state, out)
    assert (state.read_bytes(), out.read_bytes()) == original


def test_readme_used_only_for_sparse_metadata_and_hashes_the_excerpt(catalog, monkeypatch):
    state, out = catalog
    monkeypatch.setattr(sync, "fetch_public_stars", lambda username: [
        repo("known"), repo("sparse", description=None, topics=[]),
    ])
    excerpts = ["A command line tool", "A command line tool", "A new skill"]
    fetched = []
    sent = []

    def readme(name):
        fetched.append(name)
        return excerpts.pop(0)

    def classify(entry, taxonomy, *, readme):
        sent.append((entry.full_name, readme))
        return Classification(["tool"], ["AI"])

    monkeypatch.setattr(sync, "fetch_readme_excerpt", readme)
    monkeypatch.setattr(sync, "classify", classify)
    for expected in [2, 0, 1]:
        assert sync.sync_catalog("example", state, out).classified == expected
    assert fetched == ["owner/sparse"] * 3
    assert sent == [("owner/known", None), ("owner/sparse", "A command line tool"), ("owner/sparse", "A new skill")]
    assert b"A new skill" not in out.read_bytes() + state.read_bytes()


def test_complete_sync_atomically_replaces_existing_catalog_files(catalog, monkeypatch):
    state, out = catalog
    stars = [repo("a")]
    monkeypatch.setattr(sync, "fetch_public_stars", lambda username: stars)
    monkeypatch.setattr(sync, "classify", lambda *a, **kw: Classification(["tool"], ["AI"]))
    sync.sync_catalog("example", state, out)

    stars.append(repo("b"))
    with state.open("rb") as old_state, out.open("rb") as old_out:
        sync.sync_catalog("example", state, out)
        assert b"owner/b" not in old_state.read() + old_out.read()
        assert b"owner/b" in state.read_bytes() and b"owner/b" in out.read_bytes()


def test_classifies_new_repositories_concurrently(catalog, monkeypatch):
    import threading

    state, out = catalog
    barrier = threading.Barrier(2, timeout=5)

    def classify(entry, taxonomy, *, readme):
        barrier.wait()
        return Classification(["tool"], ["AI"])

    monkeypatch.setattr(sync, "fetch_public_stars", lambda username: [repo("a"), repo("b")])
    monkeypatch.setattr(sync, "classify", classify)
    assert sync.sync_catalog("example", state, out).classified == 2
    assert [r["full_name"] for r in json.loads(out.read_text())["repositories"]] == ["owner/a", "owner/b"]


def test_failed_classification_keeps_completed_labels_for_reuse_without_publishing(catalog, monkeypatch):
    state, out = catalog
    monkeypatch.setattr(sync, "fetch_public_stars", lambda username: [repo("old")])
    monkeypatch.setattr(sync, "classify", lambda *a, **kw: Classification(["skill"], ["web"]))
    sync.sync_catalog("example", state, out)
    published = out.read_bytes()

    stars = [repo("old"), repo("done"), repo("bad")]
    calls = []

    def classify(entry, taxonomy, *, readme):
        calls.append(entry.full_name)
        if entry.full_name == "owner/bad":
            raise ClassificationError("invalid model output")
        return Classification(["tool"], ["AI"])

    monkeypatch.setattr(sync, "fetch_public_stars", lambda username: stars)
    monkeypatch.setattr(sync, "classify", classify)
    with pytest.raises(ClassificationError, match="owner/bad"):
        sync.sync_catalog("example", state, out)
    assert out.read_bytes() == published
    cached = json.loads(state.read_text())["repositories"]
    assert set(cached) == {"owner/old", "owner/done"}

    calls.clear()
    monkeypatch.setattr(sync, "classify", lambda entry, *a, **kw: calls.append(entry.full_name)
                        or Classification(["tool"], ["AI"]))
    summary = sync.sync_catalog("example", state, out)
    assert calls == ["owner/bad"]
    assert summary.classified == 1
    assert len(json.loads(out.read_text())["repositories"]) == 3
