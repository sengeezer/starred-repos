import io
import json
from urllib.error import HTTPError

import pytest

from starred_catalog import github_api
from starred_catalog.github_api import GitHubAPIError, fetch_public_stars, fetch_readme_excerpt


def star(name, **fields):
    return {
        "starred_at": "2026-01-02T03:04:05Z",
        "repo": {
            "full_name": f"owner/{name}",
            "html_url": f"https://github.com/owner/{name}",
            "private": False,
            "visibility": "public",
            "topics": ["catalog"],
            "description": None,
            "language": None,
            "stargazers_count": 12,
            **fields,
        },
    }


class Response(io.BytesIO):
    def __init__(self, body, link="", status=200):
        super().__init__(body)
        self.headers = {"Link": link}
        self.status = status


def test_follows_pages_and_normalizes_public_metadata(monkeypatch):
    first = "https://api.github.com/users/example/starred?per_page=100"
    second = "https://api.github.com/user/123/starred?per_page=100&page=2"
    pages = {
        first: Response(
            json.dumps([star(f"repo-{i}") for i in range(100)]).encode(),
            f'<{second}>; rel="next", <{second}>; rel="last"',
        ),
        second: Response(
            json.dumps([
                star("final", description="A tool", language="Python"),
                star("private", private=True),
                star("internal", visibility="internal"),
            ]).encode()
        ),
    }

    def request(req, **kwargs):
        assert req.get_header("Accept") == "application/vnd.github.star+json"
        return pages.pop(req.full_url)

    monkeypatch.setattr(github_api, "urlopen", request)
    result = fetch_public_stars("example")
    assert len(result) == 101
    assert result[0].starred_at == "2026-01-02T03:04:05Z"
    assert result[0].description is result[0].language is None
    assert result[-1].full_name == "owner/final"
    assert result[-1].description == "A tool"
    assert result[-1].language == "Python"
    assert result[-1].topics == ["catalog"]
    assert result[-1].stargazers_count == 12


def test_valid_empty_first_page(monkeypatch):
    monkeypatch.setattr(github_api, "urlopen", lambda *a, **kw: Response(b"[]"))
    assert fetch_public_stars("example") == []


def test_uses_workflow_token_for_rate_limit_headroom_when_present(monkeypatch):
    seen = []

    def request(req, **kwargs):
        seen.append(req.unredirected_hdrs.get("Authorization"))
        return Response(b"[]")

    monkeypatch.setattr(github_api, "urlopen", request)
    monkeypatch.setenv("GITHUB_TOKEN", "workflow-token")
    fetch_public_stars("example")
    monkeypatch.delenv("GITHUB_TOKEN")
    fetch_public_stars("example")
    assert seen == ["Bearer workflow-token", None]


@pytest.mark.parametrize("status", [403, 500])
def test_http_errors_fail_explicitly(monkeypatch, status):
    def request(req, **kwargs):
        raise HTTPError(req.full_url, status, "error", {}, None)

    monkeypatch.setattr(github_api, "urlopen", request)
    with pytest.raises(GitHubAPIError, match=str(status)):
        fetch_public_stars("example")


@pytest.mark.parametrize("body", [
    b"[broken",
    b'{"message":"failed"}',
    b'[{"starred_at":"yesterday","repo":{}}]',
    json.dumps([star("bad", html_url="javascript:alert(1)")]).encode(),
])
def test_malformed_responses_fail_explicitly(monkeypatch, body):
    monkeypatch.setattr(github_api, "urlopen", lambda *a, **kw: Response(body))
    with pytest.raises(GitHubAPIError):
        fetch_public_stars("example")


def test_unexpected_empty_later_page_is_not_partial_success(monkeypatch):
    pages = iter([
        Response(
            json.dumps([star("first")]).encode(),
            '<https://api.github.com/users/example/starred?per_page=100&page=2>; rel="next"',
        ),
        Response(b"[]"),
    ])
    monkeypatch.setattr(github_api, "urlopen", lambda *a, **kw: next(pages))
    with pytest.raises(GitHubAPIError, match="empty"):
        fetch_public_stars("example")


@pytest.mark.parametrize("link", [
    '<https://api.github.com/user/1/starred?per_page=100&page=8>; rel="last"',
    '<https://api.github.com/user/1/starred?per_page=100&page=2>; rel=next',
    'garbage, <https://api.github.com/user/1/starred?page=2>; rel="next"',
    '<https://api.github.com/user/1/starred?page=2>; rel="next", <https://api.github.com/user/1/starred?page=3>; rel="next"',
])
def test_malformed_or_contradictory_pagination_fails_closed(monkeypatch, link):
    monkeypatch.setattr(github_api, "urlopen",
                        lambda *a, **kw: Response(json.dumps([star("first")]).encode(), link))
    with pytest.raises(GitHubAPIError, match="pagination"):
        fetch_public_stars("example")


def test_final_page_with_first_and_prev_links_is_complete(monkeypatch):
    first = "https://api.github.com/users/example/starred?per_page=100"
    last = "https://api.github.com/user/1/starred?per_page=100&page=2"
    pages = {
        first: Response(json.dumps([star("one")]).encode(), f'<{last}>; rel="next", <{last}>; rel="last"'),
        last: Response(json.dumps([star("two")]).encode(), f'<{first}>; rel="first", <{first}>; rel="prev"'),
    }
    monkeypatch.setattr(github_api, "urlopen", lambda req, **kw: pages.pop(req.full_url))
    assert [r.full_name for r in fetch_public_stars("example")] == ["owner/one", "owner/two"]


@pytest.mark.parametrize("visibility", ["secret", None, 3])
def test_unrecognized_visibility_fails_instead_of_dropping(monkeypatch, visibility):
    monkeypatch.setattr(github_api, "urlopen", lambda *a, **kw: Response(
        json.dumps([star("ok"), star("odd", visibility=visibility)]).encode()))
    with pytest.raises(GitHubAPIError, match="visibility"):
        fetch_public_stars("example")


def test_readme_excerpt_is_bounded_and_omits_code_fences(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    def request(req, **kwargs):
        assert req.full_url == "https://api.github.com/repos/owner/repo/readme"
        assert not req.has_header("Authorization")
        assert req.get_header("Accept") == "application/vnd.github.raw+json"
        return Response(b"# Tool\n\n```python\nsecretlike()\n```\n\n      indented()\n\n" + b"text " * 5000)

    monkeypatch.setattr(github_api, "urlopen", request)
    excerpt = fetch_readme_excerpt("owner/repo")
    assert excerpt.startswith("# Tool\n")
    assert "secretlike" not in excerpt and "indented()" not in excerpt
    assert len(excerpt) <= 2_000


@pytest.mark.parametrize("status", [404, 403])
def test_only_missing_readme_is_optional(monkeypatch, status):
    def request(req, **kwargs):
        raise HTTPError(req.full_url, status, "error", {}, None)

    monkeypatch.setattr(github_api, "urlopen", request)
    if status == 404:
        assert fetch_readme_excerpt("owner/repo") is None
    else:
        with pytest.raises(GitHubAPIError, match="403"):
            fetch_readme_excerpt("owner/repo")
