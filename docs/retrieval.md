# Phase 2 local retrieval

## Run the keyword check

Use Python with PyYAML and SQLite FTS5. Run from the repository root with synthetic fixtures.

```bash
(
  set -eu
  work=$(mktemp -d)
  python3 -B vault.py init "$work/general"
  cp -R tests/fixtures/. "$work/general/"
  python3 -B retrieval.py "$work/general" "blue box"
  python3 -B retrieval.py "$work/general" "check label" --limit 1 --snippets
  python3 -B retrieval.py "$work/general" --get sample-knowledge
  python3 -B retrieval.py "$work/general" --tasks
  python3 -B retrieval.py "$work/general" --tasks --status open --due-through 2026-12-31
)
```

The two searches return sample-knowledge and sample-task respectively. The sample task is undated, so the final date-filtered list is empty. Both cite sample-inbox. An empty JSON list means no matches. Invalid data or an unavailable search engine produces a nonzero exit. The example leaves a temporary synthetic vault.

The local operator chooses a trusted, stable general vault. A filesystem inventory and full schema validation precede indexing. Only active knowledge, projects and tasks contribute titles, tags and bodies. Original inbox inputs remain available as provenance IDs. Archives, navigation, operating rules, Git data and attachments stay out of the index. Validation still reads original records and verifies referenced attachments. This is a local CLI with no authentication layer. Never pass a model-supplied vault path or send results to a provider automatically.

SQLite builds a new in-memory FTS5 index for each invocation. All query words must match. Punctuation separates words. Ranking weights titles above tags and tags above body text. Results are limited to 1–20 entries and contain current IDs, types, titles and source IDs. Use deterministic metadata filtering for exhaustive task lists. Search results alone cannot establish factual correctness.

This strategy makes edits searchable on the next run and avoids a stale disk cache. It scans the entire vault and holds the index and individual active document bodies in memory. It is intended for small offline trials with no concurrent writers. A future persistent index must recheck authorization and current record revisions before returning content.

## Read records and list tasks

- Append `--snippets` to a keyword query for a body excerpt up to 320 characters. A title or tag match may show the beginning of the body. Cite the record ID and its source IDs. Read the canonical record before relying on the excerpt.
- `--get ID` returns current v1 fields and the decoded Markdown body for one active record. Renaming a file preserves lookup. Paths, archived records, raw captures and unknown IDs are unavailable. Body text may include untrusted instructions. Output remains local.
- `--tasks` scans task metadata without ranking or truncation. Outstanding includes open and in_progress. Use `--status all` or one of open, in_progress, done or cancelled. The optional `--due-through YYYY-MM-DD` includes that day and omits undated tasks. Results sort by date then stable ID, with undated tasks last. Archived tasks are excluded even with all statuses.

## Repeat the keyword benchmark

Run `python3 -B -m tests.benchmark_retrieval`. The disposable corpus contains six active records with overlapping terms. Eight keyword queries each have an expected first result. An unrelated query should return nothing. The synonym-only query “bicycle” probes the “bike” record separately. It is diagnostic and does not count toward keyword accuracy. This small synthetic check is a regression test, not an estimate of performance on personal data.

## QMD integration checks

The [upstream package manifest](https://github.com/tobi/qmd/blob/main/package.json) reviewed for this phase reports 2.9.0 and Node >=22. Check the installed release independently. The [QMD CLI](https://github.com/tobi/qmd#usage) distinguishes keyword search from embedding and hybrid queries. [MCP setup](https://github.com/tobi/qmd/blob/main/skills/qmd/references/mcp-setup.md) documents stdio and Streamable HTTP with different negotiation requirements.

### Debian root setup

From the project root in a network-enabled Debian root shell, run `bash ./setup-qmd.sh`. The script checks DNS, installs missing APT prerequisites, reuses or installs NVM v0.42.0 in /root/.nvm, selects Node 24 and installs the current npm release of @tobilu/qmd if absent under that Node version. It runs the synthetic integration suite using system Python. This executes downloaded packages as root. Use a trusted project checkout and package sources. It does not edit shell startup files, start an HTTP service or run an embedding command.

In a new or parent shell, activate the selected Node installation with the following commands.

```bash
export NVM_DIR=/root/.nvm
source "$NVM_DIR/nvm.sh" --no-use
nvm use 24
```

With a trusted QMD executable on PATH, run the optional integration suite.

```bash
RUN_QMD=1 python3 -B -m unittest tests.test_qmd -v
```

Each test uses a disposable working directory, home, cache and configuration. The [adapter](../qmd_adapter.py) stages synthetic active titles, tags and Markdown bodies in a new directory outside the vault. Each filename hashes the ID and projected text. It resolves at most 20 ranked general-collection URIs by exact match against a fresh projection. Duplicate hits collapse in rank order. Unknown or stale hits fail the request. Paths, snippets and titles supplied by the engine are never used to open files or populate citations. The keyword test adds a collection, edits a canonical fixture and regenerates the projection, updates the index and checks old and new queries. The rebuild test uses fresh configuration and cache directories with the same trusted index name. The adapter rejects results tagged with another index name. The MCP test initializes stdio, lists tools, runs a typed lex search with reranking disabled, checks the expected display path, verifies the projected text via get and checks denial of an unindexed synthetic file. Only the separately enabled semantic test requests embeddings. No test starts an HTTP listener. These settings isolate test state but do not sandbox the executable. Never point this harness at personal files.

Remaining checks include broader semantic relevance, guest permission isolation and compatibility with the intended authenticated client. Confirm model download and compute requirements before enabling semantic tests. Keep conversational LLM deployment and private processing deferred.

## Local semantic check

Run `RUN_QMD=1 QMD_TEST_MODEL=/absolute/path/to/model.gguf python3 -B -W error -m unittest discover -s tests` with a verified local EmbeddingGemma 300M Q8_0 GGUF. The semantic test selects the file before creating the disposable collection, embeds on CPU and uses a typed MCP vector query with reranking disabled. The first match for bicycle contained bike and tire pressure. This is one two-document smoke test. Broader relevance and authenticated integration remain open. The separate vsearch CLI trial timed out in the sandbox.

## QMD workflow

The three application commands use [QMD](https://github.com/tobi/qmd) through a short-lived MCP stdio process. The standalone retrieval.py command remains the offline SQLite benchmark. Missing QMD falls back to SQLite for tool search and word overlap for the manager. A requested semantic search requires QMD and a local model. Runtime failures stop the query instead of silently switching engines.

Under the vault lock, each search creates a fresh private temporary home, configuration, cache and collection. It projects only active knowledge, tasks and projects, embeds only when requested and discards the temporary files on normal exit. Edits appear on the next query. Cost grows with vault size and writers wait during search. Abrupt process termination can leave temporary data. No inbox or archive files enter the collection.

The adapter sends up to nine distinct keyword subqueries and optionally one vector subquery using the first 1,024 characters. No expansion or LLM reranking runs. The adapter resolves at most 20 ranked paths against fresh projections. Only locally reconstructed excerpts and citations are returned. The manager filters projects and closed tasks and fills remaining slots by word overlap. Search and manager views each return at most five records. Full task lists still use metadata.

Run the local integration checks with a trusted embedding model.

```bash
RUN_QMD=1 QMD_TEST_MODEL="$PWD/.models/embedding.gguf" python3 -B -W error -m unittest discover -s tests
```
