import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from starred_catalog.classifier import ClassificationError
from starred_catalog.github_api import GitHubAPIError
from starred_catalog.sync import sync_catalog

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh the public starred repository catalog.")
    parser.add_argument("--username", default="sengeezer", help="GitHub account whose public stars to list")
    args = parser.parse_args()
    try:
        summary = sync_catalog(args.username, ROOT / "data/catalog.json", ROOT / "site/catalog.json")
    except (GitHubAPIError, ClassificationError, OSError, ValueError) as exc:
        print(f"Catalog refresh failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(asdict(summary)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
