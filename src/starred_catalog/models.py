import re
from dataclasses import dataclass

REPO_NAME = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+")


@dataclass(frozen=True)
class StarredRepo:
    full_name: str
    html_url: str
    description: str | None
    topics: list[str]
    language: str | None
    stargazers_count: int
    starred_at: str
