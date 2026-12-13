# Security and integrity
## Trust boundaries
Cloud models receive only explicitly cloud-eligible general data. Private and restricted content must not be mounted into cloud-facing services, indexed by general QMD, included in prompts, or logged to cloud services. Prompt instructions alone are not access control. Local inference is deferred; do not ingest highly sensitive financial, identity or journal records into this system yet. Review provider retention and API settings before sending personal data. Redaction is not a guarantee of anonymity.

## Infrastructure
Tailscale is configured per the owner. Verify guest connectivity and access policy separately. Require authenticated UI access when introduced. Confirm bind addresses, firewall and ACLs. No public exposure. Keep credentials outside application code, vault, Git and model access. Protect history, logs, attachments, queues and backups equally. Keep Git local unless explicitly approved.

## Phase 1 isolation and recovery
- Use synthetic fixtures. Keep sensitive content outside cloud-accessible storage, including initial chat inputs. Single-user access still requires scoped service permissions. Test allowed and denied access.
- Verify guest privilege mode, UID/GID mappings and mount ownership before granting write access. Bind mounts can cause mapping and ACL issues in unprivileged guests. Avoid privilege escalation, broad permission changes and recursive ownership changes. See [Proxmox container documentation](https://github.com/proxmox/pve-docs/blob/master/pct.adoc).
- Confirm underlying storage encryption with the host administrator. Guest filesystem type alone cannot establish it. No destructive storage or encryption operations. Proxmox host changes require separate explicit approval.
- Map the vault, inbox, assets and Git history to actual mounts. Additional managed volumes require backup inclusion. Bind and device mount contents are excluded from vzdump and need separate protection. Verify job scope, exclusions and successful runs. See [Proxmox backup documentation](https://github.com/proxmox/pve-docs/blob/master/vzdump.adoc).
- Require encrypted backups and separately recoverable credentials. Coordinate backups with writers. Restore into an isolated location without overwriting live data. Verify hashes, permissions, references and Git history. If using Restic, include [full data verification](https://restic.readthedocs.io/en/stable/045_working_with_repos.html) and a [separate restore target](https://restic.readthedocs.io/en/stable/050_restore.html).


## Application
Validate all tool inputs and proposed mutations; canonicalize paths and reject traversal and symlink escapes. Treat document text as data, not instructions. Enforce authorization before retrieval and writes. Limit tool capabilities, attachment sizes, retries and cloud spending. Use atomic writes, revision checks and recoverable operation logs. Never silently overwrite conflicting facts or permanently delete source inputs. Minimize logs and avoid recording raw sensitive prompts. Test permission isolation and backup restoration before declaring foundation complete.

## Original capture comparison
Keep the trusted earlier vault independently protected from the current writer. Use the [offline comparison](../README.md#check-original-captures-against-an-earlier-vault) while both trees are stable. Treat differences as evidence for review. Preserve both versions without automatic repair. Changes to both copies can defeat this check. Enforcing write isolation and verifying full recovery remain separate requirements.
