# Starred Repositories Catalog Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a public GitHub Pages catalog of `sengeezer`'s public starred repositories with incremental AI labels, editable overrides, and combined search/facets.

**Architecture:** A Python sync job fetches the complete public star list, incrementally classifies new or changed repositories through one low-cost LLM provider, and commits its validated catalog state to the personal repository. A small static HTML/CSS/JavaScript site reads generated JSON and is deployed by GitHub Actions on a six-hour schedule or manual dispatch.

**Tech Stack:** Python 3.12 standard library for API access and sync; pytest for Python tests; vanilla HTML/CSS/JavaScript and Node's built-in test runner for the client; Playwright for browser-level checks; GitHub Actions and GitHub Pages.

**Spec:** `files/2026-12-19-starred-repositories-design.md` (approved design; copy to `docs/superpowers/specs/2026-12-19-starred-repositories-design.md` when bootstrapping the repo)

## Global Constraints

- The repository is public and owned by the user's personal account, outside any organization.
- The site is public, static, and has no runtime server or login.
- Only public starred repository metadata is catalogued or published; private repositories are out of scope.
- Each repository may have multiple types from `tool`, `library`, `skill`, `book`, `tutorial`, `dataset`, `project`, `other` and multiple subjects from `AI`, `programming`, `web`, `data`, `infrastructure`, `design`, `security`, `productivity`, `other`.
- Version-controlled manual overrides take precedence over generated labels and remain editable through GitHub.
- The workflow runs at `17 */6 * * *` UTC and supports `workflow_dispatch`; refresh timing is best effort, not real time.
- The AI credential is an Actions secret only; never commit it or publish it in site assets.
- A failed sync or classification must not replace the last successful catalog with empty or partial data.
- The public site displays the catalog's actual refresh timestamp.
- Treat repository metadata and README excerpts as untrusted input; validate model output and render user-controlled text as text, not HTML.

## Review Focus

- Empty, paginated, malformed, rate-limited, or unavailable GitHub API responses must not be mistaken for an empty successful catalog; test pagination, empty-list handling, explicit errors, and preservation of the prior state in Tasks 2 and 4.
- Invalid model JSON or labels outside the approved taxonomy must fail visibly without corrupting the stored catalog; test in Tasks 3 and 4.
- A manual override of one facet must not silently erase the generated other facet, while an explicit empty override must clear that facet; test in Task 3.
- Repository metadata containing HTML/script-like text must remain inert in the UI; test in Task 5.
- Combined search and filters must apply predictably and a no-match state must remain recoverable; test in Task 5.

---

### Task 1: Create the personal repository and scaffold

**Files:**
- Create: `README.md`
- Create: `docs/superpowers/specs/2026-12-19-starred-repositories-design.md`
- Create: `docs/superpowers/plans/2026-12-19-starred-repositories-plan.md`
- Create: `pyproject.toml`
- Create: `package.json`
- Create: `package-lock.json`
- Create: `.gitignore`

**Interfaces:**
- Consumes: the approved design and this plan.
- Produces: public clone `sengeezer/starred-repos`, default branch `main`, plus a Python/JavaScript test scaffold. The repo name was available when checked on 2026-12-19; verify before creating.

- [ ] **Step 1: Create and clone the personal public repository**

Run: `gh repo create sengeezer/starred-repos --public --clone`

Expected: repository owner is `sengeezer`, `isPrivate` is `false`, and the local clone is ready. If the name is no longer available, stop and ask before choosing another name.

- [ ] **Step 2: Add the approved design, plan, project metadata, and ignore rules**

Add the approved design and plan at the paths listed above. Configure Python `>=3.12` with no runtime dependencies and pytest as a test extra; configure Node scripts and `@playwright/test` as a development dependency, then commit the lockfile. Configure pytest for `tests/python`, Node's built-in test runner for `tests/js`, and ignore Python environments, caches, `node_modules`, Playwright output, and generated `site/catalog.json`.

- [ ] **Step 3: Verify repository ownership and test discovery**

Run: `gh repo view sengeezer/starred-repos --json name,owner,isPrivate`, `python -m pip install -e '.[test]'`, `npm ci`, `python -m pytest --collect-only`, and `node --test --test-reporter=spec`

Expected: personal owner `sengeezer`, public visibility, and both test commands succeed (zero tests is acceptable at scaffold stage).

- [ ] **Step 4: Commit the scaffold**

Commit as `chore: scaffold starred repository catalog`.

### Task 2: Fetch and normalize public stars

**Files:**
- Create: `src/starred_catalog/models.py`
- Create: `src/starred_catalog/github_api.py`
- Create: `tests/python/test_github_api.py`

**Interfaces:**
- Consumes: the empty Python package scaffold from Task 1.
- Produces: `StarredRepo(full_name: str, html_url: str, description: str | None, topics: list[str], language: str | None, stargazers_count: int, starred_at: str)` and `fetch_public_stars(username: str) -> list[StarredRepo]`.

- [ ] **Step 1: Test pagination, timestamp normalization, and an empty star list**

Add mocked HTTP-response tests for two pages of 100-per-page results, the `starred_at` envelope, optional/null description and language fields, and a valid empty first page.

- [ ] **Step 2: Run the focused tests and verify failure**

Run: `python -m pytest tests/python/test_github_api.py -q`

Expected: failures because the model and fetch function are not implemented.

- [ ] **Step 3: Implement typed metadata parsing and public API pagination**

Use the public `GET /users/{username}/starred` endpoint with `per_page=100`, the star-media-type Accept header, and follow pagination until exhausted. Parse the star timestamp and repository metadata without converting a null description into an error. Raise a typed `GitHubAPIError` for non-success status, malformed JSON, or malformed response shape; never return `[]` for an error. Use `urllib.request` so runtime dependencies remain minimal.

- [ ] **Step 4: Test API failures explicitly**

Add tests for HTTP 403/rate limit, HTTP 500, malformed JSON, and a malformed page; assert each raises `GitHubAPIError` and does not masquerade as an empty result.

- [ ] **Step 5: Run the focused tests**

Run: `python -m pytest tests/python/test_github_api.py -q`

Expected: all tests pass, including the review-focus empty and paginated cases.

- [ ] **Step 6: Commit the fetcher**

Commit as `feat: fetch public starred repositories`.

### Task 3: Add taxonomy, LLM classification, and overrides

**Files:**
- Create: `data/taxonomy.json`
- Create: `data/overrides.json`
- Create: `src/starred_catalog/classifier.py`
- Create: `src/starred_catalog/overrides.py`
- Create: `tests/python/test_classifier.py`
- Create: `tests/python/test_overrides.py`

**Interfaces:**
- Consumes: `StarredRepo` from Task 2.
- Produces: `Taxonomy(types: tuple[str, ...], subjects: tuple[str, ...])`, `Classification(types: list[str], subjects: list[str])`, a provider adapter implementing `classify(repo: StarredRepo, taxonomy: Taxonomy) -> Classification`, and `apply_overrides(generated: Classification, override: Mapping[str, list[str]]) -> Classification`.

- [ ] **Step 1: Add taxonomy and override fixture files**

Write the exact approved labels from Global Constraints to `data/taxonomy.json`. Initialize `data/overrides.json` as an empty object keyed by repository `owner/name`; each optional `types` or `subjects` key replaces only that facet, and an explicit empty list clears it.

- [ ] **Step 2: Test output validation and per-facet override behavior**

Test valid multi-label output; missing/extra JSON fields; malformed JSON; unknown labels; a type-only override preserving generated subjects; and an explicit empty subject override clearing subjects.

- [ ] **Step 3: Run focused tests and verify failure**

Run: `python -m pytest tests/python/test_classifier.py tests/python/test_overrides.py -q`

Expected: failures until classifier validation and override merging exist.

- [ ] **Step 4: Select and implement a cost-conscious provider adapter**

At implementation time, check current provider availability and pricing, select one provider/model, and tell the user the estimated one-time backfill and recurring classification cost before asking them to add its key. Implement the adapter behind the defined interface, reading its key only from the `STARRED_AI_API_KEY` environment variable. Send repository metadata as untrusted data and request structured JSON with taxonomy-bounded labels. Do not fetch a README unless the bounded excerpt is needed to classify an ambiguous entry.

- [ ] **Step 5: Implement taxonomy validation and overrides**

Reject invalid/missing output with a typed `ClassificationError`; do not silently substitute plausible labels. Validate override facets against the same taxonomy. Merge each specified override facet independently; preserve the generated value for any omitted facet.

- [ ] **Step 6: Run focused tests and commit**

Run: `python -m pytest tests/python/test_classifier.py tests/python/test_overrides.py -q`

Expected: all pass. Commit as `feat: classify stars with editable overrides`.

### Task 4: Implement incremental, failure-safe synchronization

**Files:**
- Create: `src/starred_catalog/sync.py`
- Create: `scripts/sync_catalog.py`
- Create: `data/catalog.json`
- Create: `tests/python/test_sync.py`

**Interfaces:**
- Consumes: `fetch_public_stars`, the Task 3 classifier, taxonomy, and overrides.
- Produces: `sync_catalog(username: str, state_path: Path, output_path: Path) -> SyncSummary(added: int, updated: int, removed: int, unchanged: int, classified: int, updated_at: str)`, persisted generated state in `data/catalog.json`, and merged site data in `site/catalog.json`.

- [ ] **Step 1: Test incremental classification and star removal**

Test that new repositories are classified, unchanged classification inputs reuse cached labels without an LLM call, changed relevant inputs are reclassified, and repositories no longer starred disappear from active output.

- [ ] **Step 2: Test failure-safe writes**

Test that a GitHub API or classification error leaves both existing catalog and published JSON byte-for-byte unchanged; test atomic replacement after a successful complete sync.

- [ ] **Step 3: Run focused tests and verify failure**

Run: `python -m pytest tests/python/test_sync.py -q`

Expected: failures until sync orchestration and atomic writes exist.

- [ ] **Step 4: Implement sync and CLI**

Hash only classification-relevant metadata for incremental decisions. Build and validate the complete result in memory before writing. Atomically replace `data/catalog.json` and `site/catalog.json` via temporary files; include an ISO-8601 UTC `updated_at` in the generated site data on every successful sync, even when star metadata did not change. Send errors to stderr with nonzero exit status.

- [ ] **Step 5: Run focused and complete Python tests**

Run: `python -m pytest tests/python -q`

Expected: all API, classifier, override, incremental-sync, and failure-safety tests pass.

- [ ] **Step 6: Commit the sync pipeline**

Commit as `feat: sync and persist the star catalog`.

### Task 5: Build the searchable static site

**Files:**
- Create: `site/index.html`
- Create: `site/styles.css`
- Create: `site/app.js`
- Create: `tests/js/catalog.test.js`
- Create: `playwright.config.js`
- Create: `tests/e2e/catalog.spec.js`

**Interfaces:**
- Consumes: `site/catalog.json` produced by Task 4.
- Produces: `filterRepositories(repositories, { query, types, subjects, sort }) -> Repository[]`; OR semantics within selected values of a facet, AND semantics across search/type/subject constraints.

- [ ] **Step 1: Test filtering, sorting, and empty results**

Use a fixture with overlapping type and subject labels. Assert search matches names/descriptions/topics/language/labels, type multi-select is OR, subject multi-select is OR, selected facets combine with AND, each approved sort is stable, and no-match input returns `[]`.

- [ ] **Step 2: Run the JavaScript unit tests and verify failure**

Run: `node --test tests/js/catalog.test.js`

Expected: failures until `filterRepositories` exists.

- [ ] **Step 3: Implement semantic, keyboard-accessible catalog controls**

Create labeled search input and type/subject multi-select controls, active-filter reset, result count, sort control, result cards, refresh timestamp, loading/error states, and no-results recovery. Load `./catalog.json` with a relative URL so the site works under a GitHub Pages project path. Render repository-provided strings using `textContent`/DOM text nodes, never `innerHTML`.

- [ ] **Step 4: Add browser tests for interaction and untrusted text**

Use a local static server and a mocked `catalog.json`. Verify search + both facets, sort, clear filters, empty results, keyboard labels, and that script-like description text is displayed inertly and never executes.

- [ ] **Step 5: Run client tests**

Run: `node --test tests/js/catalog.test.js`, `npx playwright install chromium`, and `npx playwright test`

Expected: all unit and browser tests pass at desktop and mobile viewport sizes.

- [ ] **Step 6: Commit the site**

Commit as `feat: add searchable catalog site`.

### Task 6: Automate refresh, persistence, and Pages deployment

**Files:**
- Create: `.github/workflows/update-catalog.yml`
- Modify: `README.md`

**Interfaces:**
- Consumes: Python sync CLI and static `site/` output from Tasks 2–5.
- Produces: a scheduled and manually triggerable workflow that commits changed `data/catalog.json` and deploys a validated static artifact to GitHub Pages.

- [ ] **Step 1: Document setup and secret requirements**

Document public-only scope, `STARRED_AI_API_KEY` secret configuration, taxonomy/override editing, schedule cadence, manual dispatch, Pages URL, and what to do when a run fails. Include the provider/model choice and cost estimate discovered in Task 3; do not put a credential in the README.

- [ ] **Step 2: Add the Actions workflow**

Schedule with `17 */6 * * *` and add `workflow_dispatch`; serialize runs with a stable concurrency group and do not cancel an active deployment. Run Python and client tests before sync/deploy. Give the build job only `contents: write` for committing changed catalog state; give the deploy job only `pages: write` and `id-token: write`. Pass `STARRED_AI_API_KEY` from the repository secret to the sync step's environment. Pin third-party Actions to reviewed immutable SHAs. Commit `data/catalog.json` only when it changed; `site/catalog.json` is a generated Pages artifact and is not committed. On any failed step do not upload/deploy. Deploy the site directory with the official Pages artifact/deploy actions.

- [ ] **Step 3: Validate workflow syntax and repository configuration**

Run the YAML linter and inspect the Actions permissions. Configure Pages source as GitHub Actions and verify `gh api repos/sengeezer/starred-repos/pages --jq .build_type` returns `workflow`. If repository settings cannot be configured through the authenticated CLI, report the exact Settings action the user needs to take.

- [ ] **Step 4: Verify without exposing or handling credentials**

After the user has independently added the AI key as a repository secret, trigger `workflow_dispatch` and inspect the run. Confirm all tests pass, a complete initial catalog is committed, the Pages deployment succeeds, and the published site has the timestamp, expected sample search/filter results, and no private metadata or secrets. Do not request the key value in chat.

- [ ] **Step 5: Commit workflow and setup documentation**

Commit as `ci: deploy refreshed star catalog to Pages`.

## Final verification

Run: `python -m pytest tests/python -q && node --test tests/js/catalog.test.js && npx playwright test`

Expected: all tests pass. Then verify the successful manual Actions run and public Pages URL before calling the implementation complete.
