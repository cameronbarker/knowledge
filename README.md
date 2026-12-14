# Personal Knowledge System

Save notes and tasks, search them, and trace each result back to its original input. The system stores records as Markdown files with YAML metadata in a local directory called a vault.

The command-line tools work today. Chat integration, server deployment, and verified backup recovery are still pending. Optional Venice AI integration lets you review proposed changes before applying them.

## Try it locally

Use Linux with Python 3.10+ and SQLite FTS5. From the repository root, install the dependencies in a virtual environment.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

Save a sample note and search for it offline. This example needs no API key, model, or running service.

```bash
work=$(mktemp -d) || exit 1
vault="$work/general"
python3 -B vault.py init "$vault"
printf 'The spare cables are in the blue box.' | python3 -B workflow.py "$vault" save knowledge Cables --id demo
python3 -B retrieval.py "$vault" "blue box"
```

Expect one result titled **Cables** with a source ID. The temporary vault remains available at `$vault` for inspection.

Keep sensitive data out of the vault. Review the [security guidance](docs/security.md) before using cloud features. Venice requests can incur charges.

## Documentation

- [Command-line guide](docs/commands.md) covers tasks, capture, UI tools, Venice, and end-to-end tests.
- [Search](docs/retrieval.md) explains keyword queries and optional QMD search.
- [Vault verification](docs/verification.md) covers validation, integrity checks, and recovery rehearsals.
- [Requirements](docs/requirements.md) and the [implementation plan](docs/implementation-plan.md) describe the goals and current scope.
- [Architecture](docs/architecture.md), [record format](docs/knowledge-schema.md), and [decisions](docs/decisions.md) explain how the system works.
