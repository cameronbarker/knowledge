# Personal Knowledge System

Save notes and tasks, search them, and trace each result back to its original input. The system stores records as Markdown files with YAML metadata in a local directory called a vault.

The command-line tools work today. Chat integration, server deployment, and verified backup recovery are still pending. Optional Venice AI integration lets you review proposed changes before applying them.

For local use, commands default to `local-vault/general` when you omit the vault path. Its starting pages and empty folder structure are kept in Git; new vault content is ignored. For example, run `.venv/bin/python -B vault.py validate --private`, `.venv/bin/python -B workflow.py brief`, or `.venv/bin/python -B retrieval.py --tasks` from this checkout. Pass an explicit vault path to operate on another vault. The default does not create the vault automatically; initialize it with `vault.py init local-vault/general` if it does not exist.

Git does not preserve private directory or file modes. After cloning, set owner-only permissions on the local vault before using `validate --private` or storing personal data.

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

## Server installation

The experimental worker runs approved jobs every 15 minutes and saves the first successful briefing each local day. Manual saves and searches work without it.

These steps assume a fresh Ubuntu guest running systemd, Python 3.10+ with SQLite FTS5, and sudo access. Before installing, review the [guest inventory](docs/implementation-plan.md#read-only-inventory) and [storage safeguards](docs/security.md). Check LXC namespace support, mapped ownership and mounts. Stop if the account, group, destinations or units already exist. Use synthetic data until backup and restore are verified.

### Install the application and initialize a new vault

Run from a trusted checkout in Bash. The application stays root-owned. Only the dedicated non-login account needs write access to the data directory. Keep unrelated files outside it.

```bash
(
  set -eu
  app=/opt/personal-knowledge-system
  vault=/srv/knowledge/general
  sudo apt-get update
  sudo apt-get install python3 python3-venv
  sudo useradd --system --user-group --no-create-home --shell /usr/sbin/nologin knowledge
  sudo mkdir -m 0755 "$app"
  sudo install -d -m 0755 "$app/templates/general"
  sudo install -m 0644 integrity.py metadata.py retrieval.py vault.py workflow.py worker.py \
    knowledge_tools.py manage.py qmd_adapter.py venice.py requirements.txt "$app/"
  sudo install -m 0644 templates/general/{AGENTS.md,index.md} "$app/templates/general/"
  sudo /usr/bin/python3 -m venv "$app/.venv"
  sudo "$app/.venv/bin/python" -m pip install -r "$app/requirements.txt"
  sudo mkdir -m 0700 /srv/knowledge
  sudo chown knowledge:knowledge /srv/knowledge
  cd "$app"
  sudo -u knowledge .venv/bin/python -B vault.py init "$vault"
  sudo -u knowledge .venv/bin/python -B vault.py validate "$vault" --private
)
```

Expect zero records. If any step fails, inspect the partial installation before continuing. Never initialize over an existing vault. For manual use, run the [CLI commands](docs/commands.md) from the installed directory as `knowledge` with `.venv/bin/python` and the full vault path.

### Test and enable scheduling

From the checkout, verify both units and run the worker once. This creates the queue and briefing state in `/srv/knowledge/general.state`.

```bash
(
  set -eu
  sudo systemd-analyze verify deploy/knowledge-worker.{service,timer}
  sudo install -m 0644 deploy/knowledge-worker.{service,timer} /etc/systemd/system/
  sudo systemctl daemon-reload
  sudo systemctl start knowledge-worker.service
  cd /opt/personal-knowledge-system
  sudo -u knowledge .venv/bin/python -B worker.py /srv/knowledge/general latest
)
```

After confirming the briefing, enable the timer. Check that the next run is listed.

```bash
sudo systemctl enable --now knowledge-worker.timer
systemctl list-timers --all knowledge-worker.timer
```

The one-shot service normally becomes inactive after success. If the briefing is missing, check the vault path, interpreter permissions and guest namespace errors. The unit discards standard output. Review diagnostics locally.

```bash
sudo systemctl status knowledge-worker.service
sudo journalctl -u knowledge-worker.service -n 50 --no-pager
```

To pause scheduling, run `sudo systemctl disable --now knowledge-worker.timer`. Let any active run finish and stop other writers before backing up or restoring `general` and `general.state` together.


## Documentation

- [Command-line guide](docs/commands.md) covers tasks, capture, UI tools, Venice, and end-to-end tests.
- [Search](docs/retrieval.md) explains keyword queries and optional QMD search.
- [Vault verification](docs/verification.md) covers validation, integrity checks, and recovery rehearsals.
- [Requirements](docs/requirements.md) and the [implementation plan](docs/implementation-plan.md) describe the goals and current scope.
- [Architecture](docs/architecture.md), [record format](docs/knowledge-schema.md), and [decisions](docs/decisions.md) explain how the system works.
