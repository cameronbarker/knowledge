# Offline vault verification

Run from the application directory using a stable vault under a trusted parent. Stop writers before comparing trees. Commands read local data only. Use the intended writer identity for permission checks. Keep reports free of private data.

## Rehearse locally

Run the suite with warnings treated as failures.

```bash
python3 -B -W error -m unittest discover -s tests -v
```

The suite uses disposable temporary directories. The following Bash example lets you inspect a separate synthetic copy manually. Run it in a subshell so its private creation mask applies only to the demo.

```bash
(
  set -eu
  umask 077
  work=$(mktemp -d)
  printf 'Synthetic workspace %s\n' "$work"
  python3 -B vault.py init "$work/general"
  for source in tests/fixtures/*/*; do
    install -m 600 "$source" "$work/general/${source#tests/fixtures/}"
  done
  python3 -B vault.py validate "$work/general" --private
  cp -a "$work/general" "$work/copy"
  python3 -B vault.py compare "$work/general" "$work/copy"
  python3 -B vault.py validate "$work/copy" --private --baseline "$work/general"
)
```

Expect three records and matching capture bytes. The manual example leaves its synthetic workspace for inspection. The automated rehearsal also tests a damaged copy.

## Locate a record error

Start with `python3 -B vault.py validate "$work/general"`. The validator stops at the first error. For record errors it normally identifies the folder. YAML syntax diagnostics include a file line number when available. A reported line can be where parsing stopped, so inspect the preceding lines too.

On a trusted local terminal, repeat the command with `--show-paths` to see the affected relative Markdown filename. Duplicate IDs identify both locations in deterministic order. Broken references identify the referring record. Control characters in filenames appear as escapes. Avoid sharing this output because filenames can contain personal information. Baseline comparisons apply this option to record validation in both trees. Tree-level and historical digest mismatch errors remain generic.

## Interpret results

- Exit 0 means the requested checks passed. Exit 1 indicates a validation, comparison or filesystem error. Exit 2 indicates invalid CLI arguments.
- `--private` checks the current effective UID against every owner, requires owner read access and directory traversal, and rejects group, other and special mode bits. Read-only originals are allowed. This does not test ACLs, parent access, application code isolation, or whether a different account can actually open a file.
- `--baseline` checks original captures by ID. An older copy can differ in layout and derived records within the v1 schema. Protect the earlier copy independently.
- `compare` expects two separate, non-nested trees from the same point in time. It checks directories including empty ones, file paths, numeric UID/GID, modes and SHA-256 of all regular files. It then validates the copy. Changes to task metadata, navigation files and unreferenced assets count as differences. File times, ACLs and extended attributes are outside this comparison.
- The private audit and comparison include any local Git directory as ordinary files. They never invoke Git or hooks. They reject links, special files and crossings to a different filesystem device. Same-device bind mounts require a separate mount review. Git history still needs independent verification.
- On failure, preserve both trees and investigate the discrepancy. Never overwrite the source or regenerate a digest merely to make validation pass.

## Evidence required for a real restore

Record a sanitized snapshot identifier, capture time, included mounts, recovery duration, tool versions, checks performed, failures and disposition. Use a separate destination. Compare against a frozen source corresponding to that snapshot when available. If the source has changed, record the exact comparison as unverified. Confirm application-level access, recovery of Git history and encrypted backup recovery separately. A local copy rehearsal alone cannot satisfy Phase 1 recovery acceptance.
