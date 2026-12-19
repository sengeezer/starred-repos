# Starred repositories catalog — design

**Status:** Proposed; awaiting user approval  
**Date:** 2026-12-19

## Intent

Create a personal, searchable and browsable catalog of the public GitHub repositories starred by `sengeezer`. The catalog is primarily for rediscovering things the user saved; public discoverability is welcome but secondary. GitHub Actions refreshes the data and GitHub Pages serves the static site.

The user selected AI-assisted labels with saved manual corrections. The source repository must be owned by the user's personal account, outside any organization. The user chose a public repository and public site, approved the starter taxonomy, prefers corrections stored in an editable version-controlled file, and has no AI-provider/model preference. Choose a cost-conscious provider/model during implementation, checking current availability and pricing. Do not create the repository until the design is approved.

## Goals

- Keep the public starred-repository list up to date on a scheduled, best-effort basis, with a manual refresh option and visible last-updated time.
- Support full-text search and independent multi-select filters for **type** (for example tool, skill, book) and **subject** (for example AI, programming).
- Keep AI-generated labels editable and preserve manual corrections across refreshes.
- Make the site usable on desktop and mobile, and link each result to its GitHub repository.
- Deploy as a static site to GitHub Pages; no runtime server or site login.

## Non-goals

- Listing private repositories or publishing private-repository metadata.
- Replacing GitHub's star/unstar feature, creating GitHub Lists, or crawling/cloning repository source.
- Building a general-purpose catalog service for multiple users.
- Guaranteeing real-time refresh; scheduled Actions can be delayed.

## User and evidence

- The user wants browsing and search for personal use; sharing is a bonus.
- The account currently has 655 stars. In a sample of 100, 73 had no GitHub topics, so topic-only classification is insufficient.
- Existing reviewed projects either generate Markdown, need a server, or lack independent type and subject facets. `starred-catalog` is useful prior art for incremental AI categorization and JSON output, not a dependency to adopt unchanged.

## Approaches considered

1. **Rules and manual corrections:** derive labels from topics, descriptions, and languages. It avoids an AI key, but the topic gap in the sample makes consistent labels unlikely.
2. **AI-assisted labels with manual corrections (selected):** classify the initial set, then only classify new or materially changed repositories; saved overrides take precedence. This best balances coverage and repeat cost. It needs an AI-provider key in Actions secrets and quality checks for uncertain classifications.
3. **Adapt `starred-catalog`:** reuse its fetch/diff/classify pipeline and add a website and two facets. It emits useful JSON, but it is very new and its current taxonomy/output requires significant changes. Prefer a small bespoke implementation borrowing the pipeline pattern rather than relying on that project.

## Proposed experience

- The home view prioritizes a search field and compact repository cards, with type and subject filters, active-filter chips, result count, and a clear-filters action.
- Cards show owner/name, description, type labels, subject labels, stars, primary language, and a direct GitHub link. Include sorting by recently starred, name, and star count.
- A small status line shows when the catalog was last refreshed. Empty search/filter results have a helpful reset action.
- Search covers repository name, owner, description, topics, language, and assigned labels.
- Keep presentation focused on utility and fast scanning; no social features or custom per-user accounts.

## Data and classification

- A scheduled workflow fetches the complete public star list through GitHub's paginated API. Keep repository metadata in generated JSON suitable for static hosting.
- Store the taxonomy and manual overrides as version-controlled data in the repository. The editable starter taxonomy, approved by the user, is types `tool`, `library`, `skill`, `book`, `tutorial`, `dataset`, `project`, `other` and subjects `AI`, `programming`, `web`, `data`, `infrastructure`, `design`, `security`, `productivity`, `other`. A repository may have multiple labels on either facet.
- On the initial run, ask the chosen LLM provider to classify every public starred repository using name, description, topics, language, and a bounded README excerpt when available. On subsequent runs, reuse stored classifications unless a repository is new or its relevant input changed.
- Store generated classifications separately from manual overrides in a simple version-controlled file that the user can edit through GitHub. Merge overrides at build time so manual values always win; allow explicit override clearing so newly generated labels can take effect again.
- Validate model output against the configured taxonomy. Preserve the last successful catalog if a refresh or classification fails; surface workflow failures in Actions rather than publishing an empty or partial success.
- Record only the fields needed for browsing. Do not include API credentials, prompt traces, or private repository metadata in Pages artifacts.

## Automation and hosting

- Create a new public repository owned by the user's personal account (outside any organization), matching the public site and optional community discoverability. The user approved this visibility.
- Use a static frontend (plain HTML/CSS/JavaScript unless implementation findings justify a small framework) and a GitHub Actions workflow to fetch, classify, build, and deploy to GitHub Pages.
- Run on an off-peak six-hour schedule and support `workflow_dispatch`. Display the data timestamp, not a claim of real-time availability.
- Store the AI provider credential only in a repository Actions secret. Use the minimum GitHub permissions needed to read public stars and deploy Pages. The public user-stars endpoint avoids requiring a personal access token for public stars; private stars remain explicitly out of scope.
- Deploy only after a successful catalog build. Keep the last published site available if a scheduled run fails.

## Security and privacy

- The Pages site and proposed repository are public. Publish only public repository metadata and user-authored category labels intended for the site.
- Never commit the LLM key or any personal access token. Restrict the workflow's token permissions and pin third-party Actions to reviewed versions or immutable SHAs.
- Treat repository names, descriptions, topics, and README excerpts as untrusted input to the classifier; request structured labels only, validate output against the taxonomy, and render all repository text as escaped text.
- Do not use generated text as executable HTML, shell commands, workflow expressions, or deployment paths.

## User decisions recorded

- AI provider/model: no preference; select a cost-conscious option during implementation after checking current availability and pricing.
- Source repository: public, owned by the user's personal account and outside any organization.
- Initial type and subject vocabulary: approved as listed above; keep it editable without code changes.
- Manual correction workflow: edit a version-controlled file through GitHub; no local helper command.

## Success criteria

- A scheduled or manually triggered successful run fetches all currently public stars and Pages shows them with a refresh timestamp.
- Search and type/subject filters can be combined and return the expected repositories; sorting and direct links work.
- New and changed repositories receive validated labels; unchanged entries are not needlessly reclassified; saved manual overrides survive syncs and take precedence.
- A failed sync/classification does not replace the published catalog with empty/partial data.
- The published site contains no credentials or private-repository metadata.

## Left to the builder

Choose the minimal static UI/test tooling, exact repository name, API pagination and rate-limit handling, safe bounded README retrieval, confidence/uncategorized behavior, provider/model after checking current options and pricing, and implementation details for preserving the last good generated artifact. Do not create the repository or begin implementation until the user approves this design.
