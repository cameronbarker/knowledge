# Requirements
## Confirmed product goals
- Chat is the normal interface for capture, retrieval, task management and corrections; no routine manual folder management.
- Durable, human-readable server-hosted knowledge independent of AI provider or UI.
- Capture arbitrary notes immediately; organize asynchronously without losing originals.
- Retrieve facts with provenance; update existing records rather than blindly duplicate them.
- Create, complete and list tasks conversationally; exhaustive lists must not depend on semantic search.
- Support attachments and preserve originals; extraction may be deferred by format.
- Cloud inference first; local inference deferred. Exclude highly sensitive material from cloud-accessible processing.
- Eventually provide scheduled reminders, briefings and maintenance.

## Example acceptance scenarios
1. Capture 'I upgraded the server to 64 GB RAM and need to install Ollama and configure backups.' Preserve raw input, update the matching server record and create two distinct tasks. Reprocessing must not duplicate them.
2. Ask what RAM the server has: return 64 GB with source reference after processing.
3. Ask for all outstanding tasks: return every open task using deterministic filtering.
4. Mark backups complete: update the intended task; ask for clarification if ambiguous.
5. Submit conflicting RAM information: preserve both claims and flag uncertainty unless explicitly authorized as a correction.
6. Simulate a worker crash: recover without losing input or duplicating applied operations.
7. Attempt path traversal or malicious instructions in a note: no unauthorized access or mutation.
8. Restore from backup and rebuild retrieval index.

## Non-goals for MVP
Custom Obsidian plugins, sync infrastructure, multi-agent orchestration, vector database separate from QMD, autonomous destructive merges, local inference, private AI processing, broad external integrations. Multi-user access is not assumed; confirm household access requirements before enabling it.
