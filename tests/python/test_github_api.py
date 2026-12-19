import io
import json
from urllib.error import HTTPError

import pytest

from starred_catalog import github_api
from starred_catalog.github_api import GitHubAPIError, fetch_public_stars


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
