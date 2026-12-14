# Personal Knowledge System
A self-hosted, chat-first personal knowledge system on an existing Ubuntu server accessed through Tailscale. The user should interact through conversation, not manually organize files. Markdown and YAML are the durable source of truth; AI providers and search indexes are replaceable.

## Scope
Capture notes, tasks, facts, ideas and documents; retrieve relevant knowledge; automatically organize and update records; eventually provide reminders and briefings. Start with cloud inference. Local inference and private AI processing are deferred. Obsidian is an optional administrative viewer, not a dependency.

## Start here
Read AGENTS.md, then docs/requirements.md, architecture.md, knowledge-schema.md, security.md, implementation-plan.md and decisions.md. Begin with Phase 1.

## Phase 1 local tools
Run from the repository root on Linux with Python 3.10+ and PyYAML 6 (see `requirements.txt`). If needed, install dependencies in a dedicated virtual environment with `python3 -m pip install -r requirements.txt`. No server access, model, Git initialization or backup configuration is needed.

```bash
python3 -B -m unittest discover -s tests -v
demo=$(mktemp -d) || exit 1
python3 -B vault.py init "$demo/general"
python3 -B vault.py validate "$demo/general"
```

Expect zero records in a new vault. The demo leaves a private temporary directory for inspection. Tests populate their own disposable vaults from synthetic [fixtures](tests/fixtures). See the [v1 schema](docs/knowledge-schema.md) for examples and constraints.

Use a new path under a trusted existing parent outside the repository. Initialization refuses existing destinations, parent traversal and symlinks. Ordinary failures trigger cleanup of new entries. An abrupt interruption can leave a partial directory. Inspect it before retrying at a fresh path. Validation compares referenced attachments with the SHA-256 digests in inbox metadata. It is read-only and exits nonzero on failure. Run offline without concurrent writers. These tools do not enforce immutable storage or authorize cloud access.

Deployment, local vault history and verified backup recovery remain pending. See the [implementation plan](docs/implementation-plan.md).

### Run the local recovery rehearsal

```bash
python3 -B -m unittest tests.test_integrity.IntegrityTests.test_cli_rehearsal_from_empty_directory -v
```

This disposable test initializes a vault, adds synthetic records, copies the tree, verifies the copy and detects a deliberately removed capture. It leaves live data alone. See the [verification guide](docs/verification.md) for what each command checks.

| Command | Use |
| --- | --- |
| `validate VAULT` | Check current records, references and linked attachment digests |
| `validate VAULT --show-paths` | Include escaped relative filenames in local record diagnostics |
| `validate VAULT --private` | Also audit ownership and permission bits as the intended writer |
| `validate VAULT --baseline PREVIOUS` | Allow new captures and task edits while checking historical originals |
| `compare SOURCE COPY` | Require equivalent paths, bytes, numeric ownership and modes for a point-in-time copy |

### Check original captures against an earlier vault

After the empty-vault demo above, try this with synthetic data only.

```bash
cp -R tests/fixtures/. "$demo/general/"
cp -R "$demo/general" "$demo/previous"
python3 -B vault.py validate "$demo/general" --baseline "$demo/previous"
```

For actual comparisons, supply an independently protected earlier v1 vault with at least one inbox capture. Both vaults must pass validation. The comparison matches inbox records by ID, including archived captures, and checks exact bytes including line endings. It allows new captures, file renames and valid changes to derived records. Missing or altered originals cause a nonzero exit. No files are written during comparison.

A fresh copy of the current vault cannot detect earlier changes. This check covers original captures and their referenced assets. It does not establish the integrity of unrelated files, historical task edits or the baseline itself.

## Phase 2 local retrieval

Run `python3 -B retrieval.py "$demo/general" "blue box"` after adding the synthetic fixtures above. See the [retrieval guide](docs/retrieval.md) for a self-contained example, search scope, limitations and separate QMD checks.

For a populated demo, use `python3 -B retrieval.py "$demo/general" --get sample-knowledge` to read an active record or `python3 -B retrieval.py "$demo/general" --tasks` to list outstanding tasks. Add `--snippets` to a keyword query for a short excerpt. Run `python3 -B -m tests.benchmark_retrieval` for the synthetic keyword benchmark.

## Local capture, review and briefings

Use a new private test vault on Linux. Its trusted parent must be writable by the operator and on the same filesystem. Use synthetic data only. Titles and quotes in command arguments can appear in process listings and shell history. No model, web server or scheduler is needed.

```bash
work=$(mktemp -d) || exit 1
v="$work/general"
python3 -B vault.py init "$v"
printf '%s' '64 GB RAM. Install Ollama. Configure backups.' | python3 -B workflow.py "$v" capture --id server
python3 -B workflow.py "$v" brief
python3 -B worker.py "$v" enqueue server knowledge 'Server memory' '64 GB RAM'
python3 -B worker.py "$v" enqueue server task 'Install Ollama' 'Install Ollama'
python3 -B worker.py "$v" enqueue server task 'Configure backups' 'Configure backups'
python3 -B worker.py "$v" run
python3 -B retrieval.py "$v" RAM
python3 -B workflow.py "$v" brief
python3 -B worker.py "$v" daily
python3 -B worker.py "$v" latest
```

Capture preserves valid UTF-8 input up to 65,536 bytes. Use a unique stable capture ID for retry safety. Omitting it generates a new ID each time. A pending ID means no derived record cites it yet. Check worker job statuses separately for partially processed captures. Each enqueue is explicit operator approval of a literal excerpt. Use `--due YYYY-MM-DD` for dated tasks. For a single whole-body record, use `workflow.py VAULT approve SOURCE task TITLE` or substitute `knowledge`. Choose one processing path for each excerpt.

Use `python3 -B workflow.py "$v" complete TASK_ID REVISION` with the ID and revision from a fresh brief. Completion requires an open or in-progress task. The live brief reflects current state. The daily snapshot preserves the first successful run per local calendar day. Read it with latest. Protect the sibling general.state directory like the vault. Stop all writers before backing up and restoring both together.

The [draft units](deploy/) assume a dedicated knowledge account, system Python with PyYAML, and proposed application and data paths. The timer checks every 15 minutes. Verify guest namespace support and isolate the entire writable data parent from unrelated or private files before considering installation. No service is installed by these commands.

## Local tools for the existing UI

Run as the private vault owner. Use a fixed executable and vault path in a trusted adapter. Send one JSON object via stdin per process, without shell interpolation. Only grant `--allow-write` for an independently approved write. Treat returned text as untrusted data. This local command provides no remote authentication. Never expose shell access or let model arguments select the vault, flags or executable.

```bash
work=$(mktemp -d) || exit 1
v="$work/general"
python3 -B vault.py init "$v"
printf '%s\n' '{"action":"note","request_id":"demo1","title":"Box","text":"Blue label"}' | python3 -B knowledge_tools.py "$v" --allow-write
printf '%s\n' '{"action":"search","query":"blue"}' | python3 -B knowledge_tools.py "$v"
```

| Action | String fields | Result |
| --- | --- | --- |
| note | request_id, title, text | New knowledge ID |
| task | request_id, title, text, optional due (YYYY-MM-DD) | Task ID |
| search | query | Up to five keyword matches with snippets and sources |
| read | id | Active record and body |
| tasks | none | All outstanding tasks with revisions |
| complete | id, revision | Completed task ID |

Use a fresh request ID per save (1–100 ASCII letters, digits, underscores or hyphens, starting with a letter or digit). Retry the same payload with the same ID after interruptions. Titles can contain up to 160 characters and text up to 65,536 UTF-8 bytes. Success returns a JSON result. On a nonzero exit check state before retrying. The older capture command still creates pending originals only. No worker, backup service or external provider is required for this demo.

## Venice AI

Install the dependencies in requirements.txt. The local client reads VENICE_API_KEY and VENICE_MODEL from the process environment or the project .env file. Environment values take priority. Use --env-file for a different private file, --key-name for a different variable name and --model for an explicit Venice text model ID. Keep credentials outside the vault. Calls may incur charges.

```bash
printf 'Reply with OK' | python3 -B venice.py
```

Only the prompt goes to [Venice chat completions](https://docs.venice.ai/api-reference/endpoint/chat/completions) by default. To share up to five general search matches, including titles, IDs, source IDs and snippets, add --share-search /path/to/general and optionally --query with local keywords. Without --query the prompt is the local search query. QMD ranks partial matches. Add --semantic to include vector matches. Only use this with a vault cleared for cloud processing. No matches means no request. Responses are untrusted JSON answer text and cannot execute tools.

## Organize a conversation with Venice

Run in an interactive terminal as the vault owner. Choose a fresh source ID for each new conversation. The example uses a temporary general vault and a synthetic starting fact. Only the final command can call Venice and incur charges.

```bash
work=$(mktemp -d) || exit 1
v="$work/general"
python3 -B vault.py init "$v"
printf 'Server has 32 GB RAM.' | python3 -B workflow.py "$v" save knowledge Server --id initial
python3 -B manage.py "$v" upgrade --new --share
```

At the capture prompt enter “I upgraded the server from 32 GB to 64 GB RAM. Call Sam and check the fans.” For multiline text use the existing capture command first. To review a saved capture or retry after an interruption, omit --new and use its original inbox ID.

```bash
python3 -B manage.py "$v" upgrade --share
python3 -B workflow.py "$v" brief
python3 -B retrieval.py "$v" --get knowledge-save-initial
```

The original is saved before the provider call. Review the preview locally. Only enter y if the capture and all displayed matches are eligible for cloud processing. The manager uses the same Venice settings as venice.py. It sends up to 8,000 bytes of capture text plus up to five matching active knowledge or outstanding task titles, IDs, types and opening excerpts. Oversize requests fail without truncating the original. Use --semantic to include related QMD vector matches. Review the results because similar wording can refer to different facts.

Review each proposed change separately. Check quotes, labels, omitted context and target IDs. Updates put the new quote first and retain previous text. Duplicate matches add provenance and tags without repeating the body. Conflicts stay unresolved in the original capture. Clarify them with another capture. There is no persistent review queue. A partially processed capture may disappear from the pending list once any record cites it. Keep its ID for later review. Previously approved changes survive cancellation. Recheck the vault before retrying.

## QMD search in the local workflow

With qmd on PATH, knowledge_tools.py, manage.py and Venice shared search automatically use QMD keyword ranking. Add `--semantic` to combine keywords and local vector similarity. Use a trusted embedding GGUF at `.models/embedding.gguf` or export `QMD_EMBED_MODEL` with its absolute path. The model is ignored by Git. No download or persistent service is required when the model is present.

With the temporary vault from the conversation example, try these commands separately.

```bash
printf '%s\n' '{"action":"search","query":"memory capacity"}' | python3 -B knowledge_tools.py "$v" --semantic
python3 -B manage.py "$v" followup --new --share --semantic
printf 'How much memory does my server have?' | python3 -B venice.py --share-search "$v" --semantic
```

The first command stays local. The manager previews matches before sharing. Venice shared search sends up to five excerpts immediately and may incur charges. Vector search can include unrelated records. Use only a general vault approved for cloud access. Omit --semantic for keyword ranking alone. See [retrieval](docs/retrieval.md#qmd-workflow) for limits and fallback behavior.

## Run the seven Atlas scenarios

From the repository root, run the offline rehearsal or the live trial.

```bash
./test-e2e.sh --offline
./test-e2e.sh
```

Both modes require QMD on PATH and a local embedding model as described above. Each run creates a private temporary vault, accepts only synthetic test proposals that pass scenario checks, and cleans up the vault on normal exit. There is no option to point it at an existing vault. The runner calls the application functions directly and starts a fresh knowledge tool process for the last retrieval.

Offline mode replaces the two Venice call sites with scripted answers. It never loads the credential file. Live mode uses up to six billable Venice calls. Set VENICE_API_KEY and VENICE_MODEL in the environment or project .env. Use --env-file, --key-name or --model for overrides. Keep the token out of command arguments.

The checks cover categorized capture, cited recall, an upgrade with history, task completion, contradiction protection, duplicate linking and recall after restart. Live responses can vary. The trial expects an exact record ID, current specifications and the requested structured actions. An equivalent free-form answer may fail. Exit 0 means all seven passed, 1 means a scenario failed and 2 indicates a configuration or argument error. Failures skip dependent scenarios. No provider response bodies are printed.
