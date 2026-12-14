# Architecture
## Current MVP

Use the existing UI. Its trusted integration chooses the vault and grants write permission per approved request. The local [JSON commands](../README.md#local-tools-for-the-existing-ui) use the existing Markdown writer and in-memory keyword search. QMD remains optional. Connection, authentication and deployment are pending. The worker and scheduled services below are outside the current scope.

## Confirmed deployment
One user initially, on an existing Ubuntu LXC guest on Proxmox VE with Tailscale already configured. Use cloud AI initially for eligible data. Local LLM deployment and private AI processing remain deferred. Markdown, YAML and original attachments remain independent of the application and its indexes.

## Local Phase 1 tools
`vault.py init` creates the general layout from two navigation and operating-rule templates plus a fixed folder list. `vault.py validate` checks the layout, applies the v1 metadata schema, then resolves IDs and asset references across the vault. The optional private audit and exact-copy comparison share the filesystem checks in `integrity.py`. Validation reads Markdown bodies in chunks and keeps record metadata in memory. All commands operate offline on explicit paths. No background service is required.

## Phase 1 deployment proposals
Prefer native Ubuntu tools inside the guest. No new daemon, network listener, nested container runtime or AI connection is needed for foundation tests. Use a guest systemd timer only if scheduled work needs one.
- Keep application code under `/opt/personal-knowledge-system` and data under `/srv/knowledge`. Retain `general/` as the vault beneath the data root, consistent with the proposed schema.
- Prefer existing guest storage if capacity, ownership and protection are suitable. Check for existing mounts before creating directories. Evaluate existing Proxmox backup jobs and encrypted Restic against the same recovery tests. Destination and tooling remain open.
- Use local vault Git history and a dedicated non-login writer with no application code write access.

## Phase 2 offline trial
The [keyword prototype](retrieval.md) validates the general vault and builds a disposable SQLite FTS5 index over active canonical records for each search. It returns current record metadata and provenance. QMD remains under evaluation for hybrid retrieval. The optional upstream tests use synthetic projections only. The QMD adapter verifies candidate URIs against current projections before returning locally reconstructed citations. Stable-ID reads and exhaustive task filters bypass ranking and use the same validated active scope.

## Proposed later components
- the existing UI for chat; cloud LLM via API for interactive and background work.
- QMD for hybrid Markdown retrieval; MCP as the proposed tool interface.
- Scoped filesystem or custom MCP tools for reading and capturing information. Do not expose unrestricted filesystem writes.
- Python worker, SQLite durable queue, Pydantic validation, LiteLLM provider abstraction (or a simpler adapter if sufficient).

## Data flows
Chat -> capture tool -> durable inbox -> worker -> classification/extraction -> QMD candidate retrieval -> proposed operations -> deterministic validation -> atomic vault updates -> Git commit -> index refresh.
Chat questions -> authorized retrieval -> source documents -> cloud model -> answer with source references. Straightforward explicit updates may bypass inbox through the same validated mutation interface. Pending inbox items must remain discoverable or clearly marked pending.

## Worker contract
Use stable input IDs and idempotency keys. Queue states: pending, processing, applied, retryable failure, review required. Store attempts and error details without secrets. Recover abandoned jobs. Serialize writes initially; use expected document revision checks. Operations: create record, patch record, link records, flag conflict; no permanent deletion. Validate paths, permissions, schemas, references, expected revisions and allowed fields. Preserve original input and evidence. Journal operation IDs so crashes between file writes, Git commits and queue updates can be reconciled. Reindex after successful changes; retry index failures independently. Treat indexes and derived task views as rebuildable.

## Retrieval and tasks
QMD is a search layer, not an authoritative database or knowledge manager. Use deterministic metadata scanning or a derived SQLite index for complete task lists, due dates and status filters. Semantic search is for discovery. Fetch canonical documents before answering. Verify QMD installation, indexing, MCP support and tool compatibility with the existing UI against current upstream docs. Provide an adapter if direct integration is unsuitable.

## Model boundary
Use a provider-neutral interface accepting structured inputs and returning validated proposed operations. Cloud initially; future Ollama adapter. Model calls must not have unrestricted shell or filesystem access. Schema validity does not imply factual correctness. Use a review queue for ambiguous merges and contradictions. Test against representative inputs before enabling automated consolidation.

## Interactive manager

The standalone manage.py command uses the Venice client and existing writer directly. Its local operator reviews the proposed changes. Only excerpts of active records are eligible as candidate context. No remote write interface or scheduled processing is enabled. See the [operator workflow](../README.md#organize-a-conversation-with-venice).

## Current search path

Knowledge tools and Venice shared search use the [QMD workflow](retrieval.md#qmd-workflow). The manager also ranks update candidates through it. A fresh projection on each read replaces background indexing. The embedding model runs locally only when semantic search is requested.
