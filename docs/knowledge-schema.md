# Knowledge schema (local v1)
Keep hierarchy shallow; descriptive filenames and stable IDs. The executable schema lives in [metadata.py](../metadata.py). The vault is separate from the application source repository.

```text
/srv/knowledge/general/
  AGENTS.md
  index.md
  inbox/
  projects/
  areas/
  knowledge/
  tasks/
  journal/
  memory/
  archive/
  assets/
```
Private/restricted storage, if created, must be outside the general mount and indexes. No sensitive content in general. Inbox originals are immutable; archive processed inputs with provenance intact. Avoid duplicating the same fact across multiple canonical records. Index files are navigation aids, not authoritative facts.

The repository-local starter vault tracks `AGENTS.md`, `index.md` and one empty `.gitkeep` in each folder so Git can retain the layout. Validation accepts only empty placeholders. All other files added to that vault are ignored by Git. The intended server vault remains separate from the code repository.

## Example record
```yaml
---
id: server-ubuntu-01
type: knowledge
schema_version: 1
title: Ubuntu server
created_at: '2026-12-13T12:00:00Z'
updated_at: '2026-12-13T12:00:00Z'
sensitivity: general
sources: [inbox-example-01]
related: []
tags: [infrastructure]
---
RAM: 64 GB
```
Example only; timestamps and IDs are illustrative. Use generated stable IDs and actual timestamps. Required common fields: id, type, schema_version, title, created_at, updated_at, sensitivity, sources. Optional related IDs and tags. Distinguish user-reported claims, verified evidence and model inference when relevant. Preserve effective dates and superseded values when useful.

## Task records
Prefer one Markdown file per task initially, with common fields plus status (open, in_progress, done, cancelled), optional due_date, project_id and completed_at. Do not invent due dates. Deterministic queries read metadata; derived indexes are disposable. Validate state transitions and ambiguous matches. Record corrections and provenance.

## Inbox records
Stable capture ID, timestamp, source channel, sensitivity, original text or attachment reference. Future processing state belongs outside the immutable source. Use relative attachment references and safe filenames. Define size limits and supported extraction formats before enabling uploads.

## Local validation contract
- Store UTF-8 Markdown directly in the matching folder. Use a YAML mapping between standalone `---` lines, with a header limit of 16,384 characters. A leading UTF-8 byte order mark, CRLF lines and a closing delimiter at end of file are accepted. The 16,384-character limit counts the opening delimiter and normalized header, excluding the byte order mark and the newline before the closing delimiter. Parsing never rewrites the original file. Capture comparison includes the exact original bytes. Unknown fields, duplicate keys, aliases, null characters and escaped surrogate code points in metadata fail. Quote dates, timestamps and strings that YAML might interpret as booleans or numbers.
- Use integer version 1 and sensitivity `general`. IDs are unique across folders, 1–128 ASCII letters, digits, underscores or hyphens, starting with a letter or digit. IDs remain stable across renames. All text fields must be nonblank. UTC timestamps use `YYYY-MM-DDTHH:MM:SSZ` with optional fractional seconds up to six digits. Updates cannot precede creation.
- `inbox` requires `channel`, empty `sources`, equal timestamps and either original body text or one `attachment`. Use `assets/filename` with an existing regular file. Filenames start with an ASCII letter or digit and allow letters, digits, dots, underscores and hyphens. Each attachment requires an accompanying `attachment_sha256` string with 64 lowercase hexadecimal characters. Quote the digest. Compute it from the original bytes before storage. Text-only captures omit both fields. For earlier fixtures, verify the original independently before adding a missing digest. No extraction occurs.
- `knowledge`, `project` and `task` live in knowledge/, projects/ and tasks/ respectively. Each cites at least one existing inbox ID in `sources`. All types may also occur in archive/. Keep areas/, journal/ and memory/ empty until their schemas are defined.
- Lists contain distinct strings. Related IDs must resolve to other records. Task project IDs must resolve to projects. Due dates use `YYYY-MM-DD`. Only done tasks may carry a completion timestamp, between creation and update inclusive. Transition checks require a future writer.
- The example above requires a corresponding inbox record. See [linked synthetic examples](../tests/fixtures) for a complete set. Validation checks current references and metadata, including SHA-256 checks of referenced assets. The optional baseline check compares original capture bytes by ID. No attachment content is interpreted.
