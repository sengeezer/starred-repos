# Starred repositories catalog

A searchable catalog of [sengeezer's public GitHub stars](https://github.com/sengeezer?tab=stars).
The [GitHub Pages site](https://sengeezer.github.io/starred-repos/) is available after the first
successful deployment. It shows the last successful refresh and supports search, sorting,
and independent multi-select filters by type and subject.

## First deployment

1. On the default branch, check **Settings → Pages → Build and deployment → Source** is set to
   **GitHub Actions**.
2. Create an API key in a billing-enabled [OpenAI project](https://platform.openai.com/api-keys)
   and add it directly in [repository Actions secrets](https://github.com/sengeezer/starred-repos/settings/secrets/actions)
   as `STARRED_AI_API_KEY`. Do not put the key in source, an issue, or a chat.
3. In [Actions](https://github.com/sengeezer/starred-repos/actions), choose **Refresh starred catalog → Run workflow**
   on the default branch.

The classifier uses [OpenAI GPT‑5.6 Luna](https://developers.openai.com/api/docs/models/gpt-5.6-luna)
with structured outputs and no reasoning effort. At $0.20 per million input tokens and
$1.20 per million output tokens, the initial ~768 repositories are estimated to cost
**$0.12–$0.25** at 500–1,000 input and 50–100 output tokens each. Each 100 new or changed
repositories cost an estimated **$0.016–$0.032**. Unchanged classification inputs are reused
without a model call. These estimates exclude retries and any provider funding minimum.
Only public repository metadata and, for entries lacking a description and topics, a bounded
public README excerpt are sent for classification. README excerpts are not stored in the catalog.

## Correct labels

Edit [`data/overrides.json`](data/overrides.json) through GitHub. Keys are case-insensitive
`owner/name` values. Set just the facet you want to change; any omitted facet retains its
generated labels. An explicit `[]` clears that facet. Delete a facet or an entire override
to let generated labels take over again. For example:

```json
{
  "example/cli": { "types": ["tool"] },
  "example/tutorial": { "subjects": [] }
}
```

Allowed labels come from [`data/taxonomy.json`](data/taxonomy.json). Editing the taxonomy can
reclassify the full catalog on the next run; update incompatible overrides at the same time.
Overrides take effect at the next successful refresh.

## Refresh and failures

GitHub Actions attempts a refresh at 00:17, 06:17, 12:17, and 18:17 UTC. Scheduled runs can be
delayed. To refresh sooner, use **Run workflow** on the default branch.

If a run fails, check its Actions logs, fix the reported API, billing, rate limit, or configuration
issue, and dispatch again. No partial pull of the star list or partial classification is published.
If a previously nonempty account suddenly returns no public stars, the job retains the existing
catalog for safety. If every public star was intentionally removed, reset `data/catalog.json` to
`{"repositories": {}}` on the default branch and run again.

## Local development

With Python 3.12+ and Node.js 22:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
npm ci
npx playwright install chromium
python -m pytest tests/python -q
npm test
npm run test:e2e
```

Tests use fixtures for the catalog, GitHub, and model interactions; they do not require a key.
