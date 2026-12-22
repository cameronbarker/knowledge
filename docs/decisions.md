# Decision log
## Confirmed direction
- Chat-first experience; folders are implementation detail.
- Existing Ubuntu server and Tailscale; Markdown/YAML durable knowledge; Obsidian optional.
- Cloud AI initially for interaction and knowledge management; local inference deferred.
- Five implementation phases, with proactive intelligence after knowledge management.
- Highly sensitive data excluded until an appropriate private processing path exists.

## Proposed technical decisions (verify before committing)
- QMD retrieval, MCP tool interface, chat through the existing UI.
- Python worker, SQLite queue, Pydantic validation, LiteLLM or minimal provider adapter.
- Local vault Git, encrypted Restic or suitable existing Proxmox backup infrastructure. Assess underlying encryption before proposing changes.
- Immutable inbox, stable IDs, one task per file, deterministic task queries, single writer initially.
- Proposed vault layout and metadata schema in knowledge-schema.md.

## 2026-12-13 — Phase 1 deployment and recovery
- **Confirmed by owner.** Use the existing Ubuntu LXC on Proxmox with configured Tailscale for one user. Reuse existing infrastructure instead of provisioning a VM or designing household access now. Verify guest limits and mapped ownership. Cloud AI comes first. Local LLM deployment and private processing stay deferred.
- **Preferred approach.** Use native guest tools to minimize dependencies. Consider containerization only for a demonstrated benefit. No host changes are authorized.
- **Proposed paths.** Separate application code at `/opt/personal-knowledge-system` from data at `/srv/knowledge`, with the general vault in `general/`. This permits separate write permissions. Existing mounts may warrant different paths.
- **Confirmed sequencing, open destination.** Proceed with synthetic vault development while evaluating existing Proxmox backups and encrypted file backups. This avoids delaying schema work. Phase 1 remains incomplete until backup and isolated recovery are verified. Phase 2 requires explicit approval.

## 2026-12-13 — Local Phase 1 implementation
- **Implemented locally.** One offline Python CLI creates and validates a new vault. Use PyYAML with explicit v1 checks and standard-library tests. This reuses the available parser and avoids a second dependency. Pydantic remains an option for the future worker. Keep schema rules in one place.
- **Implemented locally.** Separate empty templates from synthetic fixtures to prevent example facts entering real vaults. Require inbox provenance for derived records. External evidence needs an inbox capture first.
- **Deferred by owner.** Provisioning and backup configuration wait for deployment. Repository tests can run independently of guest inventory.

## 2026-12-13 — Attachment integrity
- **Implemented in local v1.** Store a SHA-256 digest beside each inbox attachment reference. Existence checks alone missed changed bytes. Keeping the digest with its source avoids a separate manifest. Validation reads each referenced asset once per run. A matching digest cannot establish authenticity if both the capture and asset were modified.

## 2026-12-13 — Historical capture comparison
- **Implemented locally.** Optional validation against a trusted previous vault detects loss or modification of an original even if its attachment digest was also rewritten. Compare raw bytes by stable capture ID so renames and archiving remain possible. Reuse the existing validator to avoid another persistent metadata format. This requires an independent compatible copy and reads both vaults.

## 2026-12-13 — Offline verification and initialization
- **Implemented locally.** Use separate comparisons for preserving original captures and checking a point-in-time copy. The second compares paths, contents and POSIX metadata for the entire vault. This avoids passing a recovery test when a legitimate-looking record or unreferenced asset is missing. Both inputs must be stable and available.
- **Local default.** Keep the single-owner mode audit optional for existing vaults. Run it during initialization. Roll back only newly created entries on ordinary errors. A crash can still leave an incomplete tree. No automatic repairs or permission changes to existing files.
- **Implemented locally.** Stream Markdown bodies through the UTF-8 decoder to avoid allocating memory proportional to the largest document. Retain the 16,384-character front matter limit. No new runtime dependency.

## 2026-12-13 — Local record diagnostics
- **Implemented locally.** Keep filenames hidden by default because they may contain personal information. Operators can request escaped relative paths with `validate --show-paths`. Only fixed messages, known field names, folders and parser line numbers are needed for routine record errors. Parsing tolerates common editor formatting while historical comparisons continue to hash raw bytes.

## 2026-12-13 — Phase 2 retrieval
- **Approved by owner.** Begin repository-side Phase 2 while Phase 1 deployment and recovery remain open.
- **Local experiment.** Use in-memory SQLite FTS5 as a reproducible keyword baseline because QMD and its runtimes are unavailable here. Rebuild per invocation to avoid cache invalidation and persistent copies during trials. This costs a full scan per query. Retain QMD as a candidate pending runtime, semantic and MCP checks.
- **Scope.** Index active knowledge, tasks and projects only. Keep inbox originals as provenance. Pending capture visibility remains a Phase 3 requirement.

## 2026-12-13 — Phase 2 retrieval boundaries
- **Implemented locally.** Resolve active records by stable ID. Keep snippets opt-in to minimize disclosure. List outstanding tasks by scanning active task metadata so ranking limits cannot hide records. Date cutoffs are inclusive and exclude undated tasks.
- **Adapter under test.** Stage disposable Markdown projections with content-derived names. Accept QMD only as a source of candidate order and reconstruct citations from the current active vault. This adds a scan and avoids trusting arbitrary paths or stale excerpts. Local QMD 2.9.0 keyword and stdio checks subsequently passed. Semantic retrieval remains unverified.

## Open questions
- Guest version, resource limits, mount types, UID/GID mapping, existing ownership, encryption and backup coverage.
- Final paths, writer identity, backup destination, retention, acceptable data loss, recovery time and credential recovery.
- Cloud provider/model, API budget, retention terms and allowed data categories.
- QMD/UI/MCP version compatibility and secure tool deployment.
- Attachment formats, extraction limits, review workflow and reminder delivery channel.
- Operational monitoring requirements.

Record future decisions with date, status, rationale, alternatives and consequences. Do not treat illustrative examples as user facts or approved configuration.

## Local workflow trial

Use Linux directory locking between cooperating writers, private same-filesystem temporary files and atomic replacement. Keep original captures immutable through the CLI. Store approved excerpt jobs and daily snapshots in a private SQLite database alongside the vault. This avoids adding operational state to the Markdown schema. It also adds a backup dependency. Deterministic IDs let interrupted jobs retry after a record is published. The trusted operator selects excerpts. Retrieved text cannot enqueue work. No model has access to these commands.

Limitations include single-writer operation, manual review of conflicts, possible leftover private temporary files on abrupt exit and no automated reconciliation with edits from external tools. Matching titles are a narrow duplicate signal. Claims with unrelated titles require human review. The queue and snapshots retain content indefinitely in this trial.

## 2026-12-13 — Simplified MVP

The owner selected the existing UI and deferred backup and restore. Keep the offline utilities available. Skip background processing for explicit saves. Each save publishes an original followed by a searchable whole-body record. A failure between writes can leave a pending original. Retry with the same request ID and payload. Raw captures stay outside retrieval. The local JSON interface defaults to read-only and relies on the local account. A trusted UI adapter must authenticate users and authorize writes before calling it. Provider and deployment choices remain open.

## 2026-12-13 — Venice AI

Owner selected Venice. Use one bounded chat request per invocation with an explicit model. Keep credential loading local. Sharing general search excerpts is opt-in. Model output has no write authority. Live verification, provider privacy settings and UI wiring remain open.

## 2026-12-13 — Interactive knowledge management

The owner requested AI organization. Use a foreground command, explicit per-capture sharing and individual approvals. Candidate selection is local. Venice proposes bounded JSON with verbatim evidence. Validate the whole response before offering actions. Check source and target revisions under the writer lock at publication. Keep the existing schema and preserve previous facts in the Markdown body. Duplicate handling links a new source to one existing record. Conflicts cannot be applied. No background services or new storage are required.

## 2026-12-13 — QMD application integration

Use QMD ranking for the manager, local search tool and shared Venice queries. Build a private disposable index at read time to avoid stale results or a second persistent store. Keep semantic matching explicit because it increases CPU time and can include unrelated cloud context. Retain deterministic task filtering and the independent SQLite benchmark.

## Local CLI default vault

The local commands use `local-vault/general` in this checkout when the vault argument is omitted. Explicit vault paths remain supported for fixtures and deployment. The default is resolved from the application files, independent of the current working directory. This is local convenience only; the planned server vault remains separate from application code and requires an explicit path.

The starter vault's two pages and empty folder placeholders are versioned as a reusable skeleton. All subsequently added vault data is ignored. The validator accepts only zero-byte `.gitkeep` files as placeholders; they are not records or attachments.
