import http.client
import json
import re
from datetime import UTC, datetime
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .models import REPO_NAME, StarredRepo


class GitHubAPIError(Exception):
    """The complete public star list could not be fetched."""


def _parse_star(entry: object) -> StarredRepo | None:
    if not isinstance(entry, dict) or not isinstance(entry.get("repo"), dict):
        raise GitHubAPIError("Malformed starred repository envelope")
    repo = entry["repo"]
    private = repo.get("private")
    if type(private) is not bool:
        raise GitHubAPIError("Missing repository privacy flag")
    if private or repo.get("visibility", "public") != "public":
        return None

    name = repo.get("full_name")
    url = repo.get("html_url")
    description = repo.get("description")
    language = repo.get("language")
    topics = repo.get("topics", [])
    stars = repo.get("stargazers_count")
    timestamp = entry.get("starred_at")
    if (
        not isinstance(name, str) or not REPO_NAME.fullmatch(name)
        or name.split("/")[1] in {".", ".."}
        or url != f"https://github.com/{name}"
        or (description is not None and not isinstance(description, str))
        or (language is not None and not isinstance(language, str))
        or not isinstance(topics, list) or any(not isinstance(t, str) for t in topics)
        or type(stars) is not int or stars < 0
        or not isinstance(timestamp, str)
    ):
        raise GitHubAPIError("Malformed public starred repository metadata")
    try:
        starred_at = datetime.fromisoformat(timestamp)
        if starred_at.tzinfo is None:
            raise ValueError("missing timezone")
        timestamp = starred_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
    except (ValueError, OverflowError) as exc:
        raise GitHubAPIError("Malformed starred_at timestamp") from exc
    return StarredRepo(name, url, description, topics, language, stars, timestamp)


def _next_page(link: str, start_path: str) -> str | None:
    candidates = re.findall(r'<([^>]+)>;\s*rel="next"', link)
    if not candidates and 'rel="next"' not in link:
        return None
    if len(candidates) != 1:
        raise GitHubAPIError("Malformed GitHub pagination link")
    url = urlsplit(candidates[0])
    if (
        url.scheme != "https" or url.netloc != "api.github.com" or url.fragment
        or not (url.path == start_path or re.fullmatch(r"/user/[0-9]+/starred", url.path))
    ):
        raise GitHubAPIError("Unexpected GitHub pagination target")
    return candidates[0]


def fetch_public_stars(username: str) -> list[StarredRepo]:
    if not re.fullmatch(r"[A-Za-z0-9-]+", username):
        raise GitHubAPIError("Invalid GitHub username")
    path = f"/users/{username}/starred"
    url = f"https://api.github.com{path}?per_page=100"
    seen_pages = set()
    repos = {}
    while url is not None:
        if url in seen_pages:
            raise GitHubAPIError("Repeated GitHub pagination link")
        seen_pages.add(url)
        try:
            request = Request(url, headers={"Accept": "application/vnd.github.star+json"})
            with urlopen(request, timeout=30) as response:
                if response.status != 200:
                    raise GitHubAPIError(f"GitHub stars request returned HTTP {response.status}")
                page = json.load(response)
                link = response.headers.get("Link", "")
            next_url = _next_page(link, path)
        except HTTPError as exc:
            raise GitHubAPIError(f"GitHub stars request returned HTTP {exc.code}") from exc
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise GitHubAPIError("GitHub stars response could not be read") from exc

        if not isinstance(page, list):
            raise GitHubAPIError("Malformed GitHub stars page: expected a list")
        if not page and (len(seen_pages) > 1 or next_url):
            raise GitHubAPIError("Unexpected empty page in paginated GitHub stars")
        for entry in page:
            repo = _parse_star(entry)
            if repo is not None:
                key = repo.full_name.lower()
                if key in repos:
                    raise GitHubAPIError("Duplicate repository across GitHub stars results")
                repos[key] = repo
        url = next_url
    return list(repos.values())
