# Implementation plan
## Current MVP • 2026-12-13

This scope supersedes the five-phase roadmap below for the current milestone.

1. Save explicit notes and tasks, search immediately, read by ID and complete tasks locally. Implemented with synthetic tests.
2. Organize explicit captures with Venice in an interactive local session. Synthetic tests cover review, updates, task extraction, duplicate linking, conflict blocking and failure recovery. Live model quality remains unverified.
3. Use the standalone backend locally. Server deployment and UI integration are outside the current scope.

Backup and restore, vault Git history, workers, scheduled jobs and semantic tuning are deferred. There is no verified recovery path. The earlier recovery criteria remain historical and unfulfilled.

## Original roadmap

Five phases; local inference deferred. Estimates are rough MVP engineering hours, not commitments. Verify server configuration and current upstream compatibility before installation.

## Phase 1 — Foundation (2–4h)
### Progress on 2026-12-13
Documentation and upstream review completed. Read-only inspection found Debian 13 with Codex as PID 1, a read-only root mount and restricted systemd and socket inspection. This is the workspace. Deployment resources, services, permissions, dependencies, Tailscale state and backup coverage remain unverified. Deployment and backup configuration are deferred until deployment approval.

Local verification on Python 3.13.5 with PyYAML 6.0.2 passed 41 tests with warnings treated as errors. Tests passed from the repository and from a separate working directory. See [verification procedures](verification.md).

| Local check | Result |
| --- | --- |
| Initialization | Private default modes, refusal to overwrite, ordinary error cleanup and preservation of unrelated files passed |
| Metadata and provenance | Valid linked fixtures, invalid fields, duplicate keys and IDs, missing sources, unsafe paths, malformed YAML and UTF-8 tested |
| Diagnostics and text compatibility | Escaped opt-in filenames, default redaction, duplicate locations, baseline errors, calendar checks, byte order marks, closing delimiters and invalid Unicode tested |
| Original inputs | Raw byte preservation, changed attachments, changes to both metadata and asset, archive moves and missing captures tested |
| Local copy rehearsal | CLI created a synthetic vault and verified a copy. The test removed a copied capture and confirmed failure while the source remained valid |
| Large body | A separate run appended 32 MiB to a synthetic inbox body. All three records passed with 302,657 peak traced Python allocation bytes during validation. This excludes interpreter and native memory |
| Recovery acceptance | Open. No backup product, encrypted repository, service account, Git history or actual restore was exercised |

### Sequence and acceptance
1. Run the [read-only inventory](#read-only-inventory). Confirm storage backing and encryption with the host administrator. Check existing backup job selection, exclusions and latest successful run. Record sanitized results only.
2. Agree on paths and writer identity before provisioning. If storage is mapped or read-only, resolve ownership and backup implications first. Do not modify the host. Review the plan with the owner before infrastructure changes.
3. Completed locally using synthetic inbox, knowledge and task fixtures. Tests verified valid records, missing fields, duplicate IDs, broken references, unsafe paths, symlink rejection and original byte preservation.
4. After approval, check paths for collisions and symlinks, provision only agreed directories and permissions, add vault operating rules and rerun tests. Verify the writer can update the vault but cannot edit code, and an unrelated account cannot read the vault. Verify no new listener. Initialize local vault history only with explicit Git authorization and verify history.
5. Select encrypted backup coverage for all relevant mounts. Restore a known backup separately and compare original inputs, attachments, checksums, ownership, modes, schema validation and Git history. Record actual results and any gaps in this file.

Local fixture validation passed. Permission isolation on the target system, Git history, backup and restore remain pending. Backup destination selection can proceed independently of vault development. Successful backup and tested recovery are required for completion. Phase 2 was approved separately by the owner.

### Read-only inventory
Use the target system’s native read-only tools. Record unavailable checks and denied access. Share only sanitized results.

- Identify the operating system, virtualization, CPU and memory limits, and available storage.
- Check proposed paths, mount options, ownership, account mappings and permissions.
- Review running services, network listeners and remote access status.
- Verify versions of Python, PyYAML, Git and selected retrieval and backup tools.
- Confirm encryption, backup coverage and exclusions for both the vault and its sibling state directory.

#### Optional Proxmox checks

On the Proxmox host, use an authorized shell. This prints selected limits, mount classifications and flags without host source paths. Review any custom mount entries locally. Check the backing storage and backup job history in Proxmox separately.

```bash
pveversion
read -r -p 'Container ID? ' ct
if [[ $ct =~ ^[0-9]+$ ]]; then
  pct config "$ct" | awk '
    /^(unprivileged|cores|cpulimit|memory|swap):/ {print}
    /^lxc\.(idmap|mount\.entry):/ {print $1, "custom entry"}
    /^(rootfs|mp[0-9]+):/ {
      src=$2
      sub(/^volume=/,"",src)
      kind=(src ~ /^\// ? "host path or device" : "managed volume")
      printf "%s %s", $1, kind
      n=split($0,a,",")
      for(i=2;i<=n;i++) if(a[i] ~ /^(mp|backup|ro|size)=/) printf " %s",a[i]
      print ""
    }'
fi
```

## Phase 2 — Retrieval (2–4h)
Install supported QMD version, configure general collection, index fixtures, test keyword/semantic retrieval and MCP interface. Define refresh strategy. Acceptance: relevant canonical records found for representative queries, updated records become searchable, private paths inaccessible, index rebuild works.

### Phase 2 progress on 2026-12-13
Owner authorized local retrieval development. [Keyword trial and upstream checks](retrieval.md) are in progress. Thirteen local retrieval tests passed alongside 41 foundation tests. Verified canonical matches and source IDs, refresh after edits, repeat builds, archival exclusion, out-of-scope content exclusion, unsafe link rejection, literal queries, limits and read-only operation. This demonstrates application filtering in temporary fixtures. OS-level isolation remains unverified.

Additional local checks verified lookup after renaming, denial of inbox and archived lookups, bounded excerpts, complete enumeration of 26 outstanding tasks, inclusive date filtering and rejection of stale or malformed simulated QMD hits. The six-record synthetic benchmark returned the expected first result for 8/8 keyword queries and zero unrelated hits. “Bicycle” did not find “bike” using literal terms. Semantic coverage remains open.

The root setup helper passed Bash syntax and simulated install, repeat-run, DNS failure and test failure checks. Live installation remains unverified.

A later local run found QMD 2.9.0 and Node v24.24.0 on PATH. All 57 tests passed with RUN_QMD=1 and warnings treated as errors. QMD found the expected record, refreshed edited text and reproduced the same citation from empty cache and configuration directories. MCP stdio discovery, lexical query and exact projected document retrieval passed. An unindexed synthetic file outside the collection was denied. Broader semantic evaluation, access isolation on the target system and authenticated client compatibility remain open.

## Phase 3 — Interaction (4–8h)
Verify authentication in the existing UI and configure the cloud API and scoped retrieval/capture tools. Implement durable inbox capture and minimal validated task/update operations. Test conversational capture, retrieval and task listing; expose pending status. Acceptance: user can capture, retrieve and manage tasks without folder access; failed capture is not reported as success; unauthorized writes denied. Use system for a week if practical before expanding automation.

## Phase 4 — Knowledge manager (15–30h)
Implement Python worker, durable SQLite queue, provider adapter, structured classification/extraction, candidate retrieval and proposed changes. Add schema and permission validation, revision checks, idempotency, retries, review queue, Git audit and index refresh. Test duplicates, conflicts, crash recovery and malicious inputs. Acceptance: representative notes automatically become correct records/tasks, originals preserved, ambiguous changes flagged, repeat processing safe. Do not enable autonomous consolidation until ingestion quality is measured.

## Phase 5 — Proactive intelligence (8–16h)
Implement scheduled briefings, due-task reminders, stale-record detection and maintenance proposals. Select delivery channel and timezone with user. Avoid duplicate notifications and silent destructive maintenance. Acceptance: scheduled jobs survive restart, reminders respect completion/cancellation, briefings link to sources, maintenance changes auditable.

## Deferred
Ollama, local model benchmarking, private processing and vision model deployment. Keep provider boundary replaceable. Total rough estimate: 31–62 hours; excludes production hardening and unexpected integration work.

## Latest local acceptance results

All 63 tests passed with warnings as errors, QMD enabled and a local embedding model. A separate CLI rehearsal applied two jobs, read a saved briefing and passed the private vault audit.

| Phase | Verified locally | Remaining |
| --- | --- | --- |
| 1 | Synthetic validation and copy rehearsal | Deployment inventory, isolation, approved history, encrypted backup and actual restore |
| 2 | Keyword refresh, rebuild, MCP reads, one synonym vector query | Broader relevance, access isolation on the target system and authenticated integration |
| 3 | CLI capture, pending list, task completion and stale revision rejection | Authenticated chat, provider policy, scoped client tools and user trial |
| 4 | Approved excerpt queue, source checks, retry after interrupted publication and same-title review | Model proposals, general conflict resolution, approved patches, Git audit and review resolution |
| 5 | Daily snapshot deduplication across restarts, due filtering and offline systemd unit verification | Scheduling on the target system and restart trial, reminder delivery, stale-record and maintenance proposals |

No deployment, external delivery or autonomous processing is enabled. Review the deployment inventory and agreed paths, account, backup coverage, provider policy and delivery channel before deployment.
