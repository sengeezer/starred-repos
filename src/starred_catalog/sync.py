import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from .classifier import (
    MODEL, PROMPT_VERSION, ClassificationError, Taxonomy, classification_input,
    classify, load_taxonomy, read_label_json, validate_classification,
)
from .github_api import GitHubAPIError, fetch_public_stars, fetch_readme_excerpt
from .models import StarredRepo
from .overrides import apply_overrides, load_overrides

CLASSIFY_WORKERS = 8


@dataclass(frozen=True)
class SyncSummary:
    added: int
    updated: int
    removed: int
    unchanged: int
    classified: int
    updated_at: str


def _fingerprint(repo: StarredRepo, readme: str | None, taxonomy: Taxonomy) -> str:
    inputs = [MODEL, PROMPT_VERSION, asdict(taxonomy), classification_input(repo, readme)]
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def _load_state(path: Path) -> dict:
    if not path.exists():
        return {}
    state = read_label_json(path)
    if not isinstance(state, dict) or not isinstance(state.get("repositories"), dict):
        raise ClassificationError("Invalid catalog state")
    previous = state["repositories"]
    for value in previous.values():
        if (
            not isinstance(value, dict) or set(value) != {"fingerprint", "labels", "repository"}
            or not isinstance(value["fingerprint"], str)
            or not isinstance(value["labels"], dict)
            or not isinstance(value["repository"], dict)
        ):
            raise ClassificationError("Invalid cached catalog entry")
    return previous


def _write_catalogs(state_path: Path, state: dict, output_path: Path, output: dict) -> None:
    if state_path.resolve() == output_path.resolve():
        raise ValueError("State and site output must be separate files")
    with ExitStack() as cleanup:
        staged = []
        for path, value in [(output_path, output), (state_path, state)]:
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False
            ) as handle:
                temp = Path(handle.name)
                cleanup.callback(temp.unlink, missing_ok=True)
                json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
            staged.append((temp, path))
        for temp, path in staged:
            os.replace(temp, path)


def _validated(repo: StarredRepo, labels: object, taxonomy: Taxonomy):
    try:
        return validate_classification(labels, taxonomy)
    except ClassificationError as exc:
        raise ClassificationError(f"{repo.full_name}: {exc}") from exc


def _save_partial_state(state_path: Path, previous: dict, entries: list, generated: dict) -> None:
    """Keep paid classifications for reuse after a failed run; the published site is left untouched."""
    if not generated:
        return
    cache = dict(previous)
    for key, repo, fingerprint, _ in entries:
        if key in generated:
            metadata = asdict(repo)
            metadata["topics"] = sorted(repo.topics)
            cache[key] = {"fingerprint": fingerprint, "labels": asdict(generated[key]), "repository": metadata}
    state_path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=state_path.parent, prefix=f".{state_path.name}.", delete=False
    ) as handle:
        temp = Path(handle.name)
        json.dump({"repositories": cache}, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(temp, state_path)


def sync_catalog(username: str, state_path: Path, output_path: Path) -> SyncSummary:
    taxonomy = load_taxonomy(state_path.with_name("taxonomy.json"))
    overrides = load_overrides(state_path.with_name("overrides.json"), taxonomy)
    previous = _load_state(state_path)
    repos = fetch_public_stars(username)
    if not repos and previous:
        raise GitHubAPIError("Refusing to replace a nonempty catalog with an empty public star list")

    sources = [
        (repo, fetch_readme_excerpt(repo.full_name) if not (repo.description or repo.topics) else None)
        for repo in repos
    ]
    entries = []
    pending = {}
    for repo, readme in sources:
        key = repo.full_name.lower()
        fingerprint = _fingerprint(repo, readme, taxonomy)
        cached = previous.get(key)
        labels = None
        if cached is not None and cached["fingerprint"] == fingerprint:
            labels = _validated(repo, cached["labels"], taxonomy)
        else:
            pending[key] = (repo, readme)
        entries.append((key, repo, fingerprint, labels))

    generated = {}
    if pending:
        with ThreadPoolExecutor(max_workers=CLASSIFY_WORKERS) as pool:
            futures = {
                pool.submit(classify, repo, taxonomy, readme=readme): key
                for key, (repo, readme) in pending.items()
            }
            try:
                for future in as_completed(futures):
                    key = futures[future]
                    repo = pending[key][0]
                    try:
                        result = asdict(future.result())
                    except ClassificationError as exc:
                        raise ClassificationError(f"{repo.full_name}: {exc}") from exc
                    generated[key] = _validated(repo, result, taxonomy)
            except BaseException:
                pool.shutdown(wait=True, cancel_futures=True)
                for future, key in futures.items():
                    if key not in generated and future.done() and not future.cancelled() and future.exception() is None:
                        try:
                            generated[key] = validate_classification(asdict(future.result()), taxonomy)
                        except ClassificationError:
                            pass
                _save_partial_state(state_path, previous, entries, generated)
                raise

    current = {}
    site_repos = []
    for key, repo, fingerprint, labels in entries:
        labels = labels or generated[key]
        metadata = asdict(repo)
        metadata["topics"] = sorted(repo.topics)
        current[key] = {"fingerprint": fingerprint, "labels": asdict(labels), "repository": metadata}
        site_repos.append({**metadata, **asdict(apply_overrides(labels, overrides.get(key, {})))})

    updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    state = {"repositories": current}
    output = {"updated_at": updated_at, "taxonomy": asdict(taxonomy), "repositories": site_repos}
    _write_catalogs(state_path, state, output_path, output)

    common = current.keys() & previous.keys()
    updated = sum(current[key] != previous[key] for key in common)
    return SyncSummary(
        added=len(current.keys() - previous.keys()),
        updated=updated,
        removed=len(previous.keys() - current.keys()),
        unchanged=len(common) - updated,
        classified=len(generated),
        updated_at=updated_at,
    )
